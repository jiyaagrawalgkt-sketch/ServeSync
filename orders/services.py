"""Transactional order, cart, token generation, and status transition services."""
import math
import secrets
from datetime import timedelta
from decimal import Decimal
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Avg
from django.utils import timezone

from inventory.models import Inventory
from menu.models import MenuItem
from .models import Order, OrderItem, OrderStatusHistory, PickupSlot

CART_SESSION_KEY = 'smart_canteen_cart'
MAX_QTY_PER_ITEM = 20


class OrderValidationError(Exception):
    """Raised when order creation or status update violates business rules."""


def get_raw_cart(session):
    cart = session.get(CART_SESSION_KEY, {})
    if not isinstance(cart, dict):
        return {}
    return cart


def save_raw_cart(session, cart):
    session[CART_SESSION_KEY] = cart
    session.modified = True


def clear_cart(session):
    session.pop(CART_SESSION_KEY, None)
    session.modified = True


def get_cart_summary(session):
    """Build live cart details strictly from database MenuItem prices and stock."""
    raw_cart = get_raw_cart(session)
    if not raw_cart:
        return {
            'items': [],
            'item_count': 0,
            'total_amount': Decimal('0.00'),
            'has_unavailable': False,
        }

    item_ids = []
    for k in raw_cart.keys():
        if str(k).isdigit():
            item_ids.append(int(k))

    menu_items = {
        m.id: m
        for m in MenuItem.objects.select_related('category', 'inventory').filter(id__in=item_ids)
    }

    items = []
    total_amount = Decimal('0.00')
    item_count = 0
    has_unavailable = False

    for item_id_str, qty in raw_cart.items():
        if not str(item_id_str).isdigit():
            continue
        item_id = int(item_id_str)
        menu_item = menu_items.get(item_id)
        if not menu_item:
            continue

        try:
            qty_int = max(1, min(int(qty), MAX_QTY_PER_ITEM))
        except (TypeError, ValueError):
            qty_int = 1

        stock = menu_item.stock_quantity
        orderable = menu_item.is_orderable and stock >= qty_int
        if not orderable:
            has_unavailable = True

        subtotal = menu_item.price * qty_int
        total_amount += subtotal
        item_count += qty_int
        items.append(
            {
                'menu_item': menu_item,
                'quantity': qty_int,
                'unit_price': menu_item.price,
                'subtotal': subtotal,
                'stock': stock,
                'is_orderable': orderable,
            }
        )

    return {
        'items': items,
        'item_count': item_count,
        'total_amount': total_amount,
        'has_unavailable': has_unavailable,
    }


def add_to_cart(session, menu_item_id, quantity=1):
    menu_item = MenuItem.objects.select_related('inventory').filter(pk=menu_item_id).first()
    if not menu_item:
        raise OrderValidationError('Selected food item does not exist.')
    if not menu_item.is_orderable:
        raise OrderValidationError(f'{menu_item.name} is currently unavailable.')

    try:
        qty_delta = int(quantity)
    except (TypeError, ValueError):
        raise OrderValidationError('Quantity must be a valid integer.')
    if qty_delta < 1:
        raise OrderValidationError('Quantity must be at least 1.')

    cart = get_raw_cart(session)
    key = str(menu_item.id)
    new_qty = cart.get(key, 0) + qty_delta

    if new_qty > MAX_QTY_PER_ITEM:
        raise OrderValidationError(f'Maximum {MAX_QTY_PER_ITEM} units allowed per item.')
    if new_qty > menu_item.stock_quantity:
        raise OrderValidationError(
            f'Only {menu_item.stock_quantity} units of {menu_item.name} available in stock.'
        )

    cart[key] = new_qty
    save_raw_cart(session, cart)
    return get_cart_summary(session)


def update_cart_item(session, menu_item_id, quantity):
    cart = get_raw_cart(session)
    key = str(menu_item_id)

    try:
        qty = int(quantity)
    except (TypeError, ValueError):
        raise OrderValidationError('Quantity must be a valid integer.')

    if qty <= 0:
        cart.pop(key, None)
        save_raw_cart(session, cart)
        return get_cart_summary(session)

    menu_item = MenuItem.objects.select_related('inventory').filter(pk=menu_item_id).first()
    if not menu_item:
        cart.pop(key, None)
        save_raw_cart(session, cart)
        raise OrderValidationError('Food item no longer exists.')

    if not menu_item.is_orderable:
        raise OrderValidationError(f'{menu_item.name} is currently unavailable.')
    if qty > MAX_QTY_PER_ITEM:
        raise OrderValidationError(f'Maximum {MAX_QTY_PER_ITEM} units allowed per item.')
    if qty > menu_item.stock_quantity:
        raise OrderValidationError(
            f'Only {menu_item.stock_quantity} units of {menu_item.name} remaining.'
        )

    cart[key] = qty
    save_raw_cart(session, cart)
    return get_cart_summary(session)


def remove_from_cart(session, menu_item_id):
    cart = get_raw_cart(session)
    cart.pop(str(menu_item_id), None)
    save_raw_cart(session, cart)
    return get_cart_summary(session)


def generate_unique_token():
    """Generate a unique, easy-to-read digital pickup token like LNCT-4829."""
    for _ in range(25):
        code = 1000 + secrets.randbelow(9000)
        token = f'LNCT-{code}'
        if not Order.objects.filter(unique_token=token).exists():
            return token
    suffix = secrets.token_hex(3).upper()
    return f'LNCT-{suffix}'


@transaction.atomic
def place_order(*, user, items_qty_map, pickup_slot_id, notes='', idempotency_key=None):
    """
    Create an Order atomically with full backend validation:
    - Idempotency check against duplicate submission
    - Locked PickupSlot capacity check
    - Locked MenuItem & Inventory availability/stock checks
    - Server-side price & total computation
    - Historical price_at_purchase snapshot
    """
    if idempotency_key:
        existing = Order.objects.filter(idempotency_key=idempotency_key, user=user).first()
        if existing:
            return existing, False

    if not items_qty_map:
        raise OrderValidationError('Your cart is empty. Please add food items before placing an order.')

    # Lock pickup slot
    slot = PickupSlot.objects.select_for_update().filter(pk=pickup_slot_id).first()
    if not slot:
        raise OrderValidationError('Selected pickup slot was not found.')
    if not slot.is_active:
        raise OrderValidationError('Selected pickup slot is currently inactive.')
    if slot.booked_count >= slot.capacity:
        raise OrderValidationError('Selected pickup slot is full. Please choose another slot.')

    # Sort IDs to prevent deadlocks across concurrent transactions
    sorted_ids = sorted(int(k) for k in items_qty_map.keys())
    menu_items = {
        m.id: m
        for m in MenuItem.objects.select_for_update().filter(id__in=sorted_ids)
    }
    inventories = {
        inv.menu_item_id: inv
        for inv in Inventory.objects.select_for_update().filter(menu_item_id__in=sorted_ids)
    }

    validated_lines = []
    total_amount = Decimal('0.00')

    for item_id in sorted_ids:
        raw_qty = items_qty_map.get(item_id) if item_id in items_qty_map else items_qty_map.get(str(item_id))
        try:
            qty = int(raw_qty)
        except (TypeError, ValueError):
            raise OrderValidationError('Invalid item quantity provided.')

        if qty < 1 or qty > MAX_QTY_PER_ITEM:
            raise OrderValidationError(f'Item quantity must be between 1 and {MAX_QTY_PER_ITEM}.')

        menu_item = menu_items.get(item_id)
        if not menu_item:
            raise OrderValidationError('One of the selected menu items no longer exists.')

        inventory = inventories.get(item_id)
        if not menu_item.available or (inventory and not inventory.availability_status):
            raise OrderValidationError(f'{menu_item.name} is currently unavailable.')
        if inventory is not None and inventory.quantity < qty:
            raise OrderValidationError(
                f'Insufficient stock for {menu_item.name}. Available: {inventory.quantity}.'
            )

        line_total = menu_item.price * qty
        total_amount += line_total
        validated_lines.append((menu_item, inventory, qty))

    # Reserve pickup slot & deduct stock
    slot.booked_count += 1
    slot.save(update_fields=['booked_count'])

    order = Order.objects.create(
        user=user,
        unique_token=generate_unique_token(),
        status=Order.Status.PLACED,
        pickup_slot=slot,
        total_amount=total_amount,
        notes=notes.strip()[:500],
        idempotency_key=idempotency_key or None,
    )

    for menu_item, inventory, qty in validated_lines:
        OrderItem.objects.create(
            order=order,
            menu_item=menu_item,
            quantity=qty,
            price_at_purchase=menu_item.price,
        )
        if inventory is not None:
            inventory.quantity -= qty
            inventory.save()

    OrderStatusHistory.objects.create(
        order=order,
        previous_status='',
        new_status=Order.Status.PLACED,
        changed_by=user,
        note='Order placed by student.',
    )

    return order, True


@transaction.atomic
def transition_order_status(*, order_id, new_status, actor, note=''):
    """
    Validate and perform an order status transition atomically.
    Enforces role authorization and state-machine validity.
    Restores inventory & slot capacity if cancelled.
    """
    order = (
        Order.objects.select_for_update()
        .select_related('pickup_slot', 'user')
        .filter(pk=order_id)
        .first()
    )
    if not order:
        raise OrderValidationError('Order not found.')

    is_staff_or_admin = actor.role in ('staff', 'admin') or actor.is_superuser
    is_owner_student = order.user_id == actor.id and actor.role == 'student'

    if not is_staff_or_admin:
        if is_owner_student and new_status == Order.Status.CANCELLED and order.status == Order.Status.PLACED:
            pass
        else:
            raise PermissionDenied('Only authorized kitchen staff or admins can update order status.')

    if new_status not in dict(Order.Status.choices):
        raise OrderValidationError(f'Unknown order status: {new_status}')

    if not order.can_transition_to(new_status):
        raise OrderValidationError(
            f'Invalid status transition from {order.status} to {new_status}.'
        )

    previous_status = order.status
    order.status = new_status
    order.save(update_fields=['status', 'updated_at'])

    if new_status == Order.Status.CANCELLED:
        slot = PickupSlot.objects.select_for_update().get(pk=order.pickup_slot_id)
        if slot.booked_count > 0:
            slot.booked_count -= 1
            slot.save(update_fields=['booked_count'])

        order_items = list(order.items.all())
        item_ids = sorted(oi.menu_item_id for oi in order_items)
        inv_map = {
            inv.menu_item_id: inv
            for inv in Inventory.objects.select_for_update().filter(menu_item_id__in=item_ids)
        }
        for oi in order_items:
            inv = inv_map.get(oi.menu_item_id)
            if inv:
                inv.quantity += oi.quantity
                inv.availability_status = True
                inv.save()

    OrderStatusHistory.objects.create(
        order=order,
        previous_status=previous_status,
        new_status=new_status,
        changed_by=actor,
        note=note.strip()[:255] or f'Status updated to {new_status}.',
    )

    return order


def _estimate_order_remaining_minutes(order_obj):
    """Estimate remaining preparation minutes for an active kitchen order."""
    items = list(order_obj.items.all())
    max_prep = max((oi.menu_item.prep_time_minutes for oi in items), default=10)
    total_qty = sum(oi.quantity for oi in items)
    base_prep = max_prep + min(6, max(0, total_qty - 1))

    if order_obj.status == Order.Status.READY:
        return 0
    if order_obj.status == Order.Status.PREPARING:
        return max(2, math.ceil(base_prep * 0.5))
    if order_obj.status == Order.Status.ACCEPTED:
        return base_prep
    return base_prep + 2


def get_queue_prediction(order=None, cart_items=None):
    """
    Predict live kitchen wait time and pickup timestamp from active pending orders
    and menu item average preparation times.
    """
    kitchen_stations = 2
    active_statuses = [Order.Status.PLACED, Order.Status.ACCEPTED, Order.Status.PREPARING]
    active_orders = list(
        Order.objects.filter(status__in=active_statuses)
        .prefetch_related('items__menu_item')
        .order_by('created_at')
    )

    # Average prep time across active orders, falling back to available menu average
    active_preps = [
        oi.menu_item.prep_time_minutes
        for ord_obj in active_orders
        for oi in ord_obj.items.all()
    ]
    if active_preps:
        avg_prep = sum(active_preps) / len(active_preps)
    else:
        avg_prep = MenuItem.objects.filter(available=True).aggregate(avg=Avg('prep_time_minutes'))['avg'] or 10.0

    if order is not None:
        if order.status == Order.Status.READY:
            now_local = timezone.localtime()
            return {
                'pending_orders_count': 0,
                'queue_position': 0,
                'avg_prep_minutes': round(avg_prep, 1),
                'estimated_wait_minutes': 0,
                'estimated_pickup_time': now_local.strftime('%I:%M %p').lstrip('0'),
                'load_level': 'Ready',
                'status_label': 'Ready at Pickup Counter',
            }
        if order.status in (Order.Status.COMPLETED, Order.Status.CANCELLED):
            return {
                'pending_orders_count': 0,
                'queue_position': 0,
                'avg_prep_minutes': round(avg_prep, 1),
                'estimated_wait_minutes': 0,
                'estimated_pickup_time': timezone.localtime(order.updated_at).strftime('%I:%M %p').lstrip('0'),
                'load_level': order.status,
                'status_label': order.status,
            }

        orders_ahead = [o for o in active_orders if o.pk != order.pk and o.created_at < order.created_at]
        ahead_count = len(orders_ahead)
        backlog_minutes = sum(_estimate_order_remaining_minutes(o) for o in orders_ahead)
        own_remaining = _estimate_order_remaining_minutes(order)
        wait_minutes = max(2, math.ceil(backlog_minutes / kitchen_stations) + own_remaining)
    else:
        ahead_count = len(active_orders)
        backlog_minutes = sum(_estimate_order_remaining_minutes(o) for o in active_orders)
        if cart_items:
            own_max = max((entry['menu_item'].prep_time_minutes for entry in cart_items), default=round(avg_prep))
            total_qty = sum(entry['quantity'] for entry in cart_items)
            own_prep = own_max + min(6, max(0, total_qty - 1))
        else:
            own_prep = round(avg_prep)
        wait_minutes = max(3, math.ceil(backlog_minutes / kitchen_stations) + own_prep)

    if ahead_count >= 6:
        load_level = 'Busy'
    elif ahead_count >= 3:
        load_level = 'Moderate'
    else:
        load_level = 'Low'

    est_pickup_dt = timezone.localtime(timezone.now() + timedelta(minutes=wait_minutes))
    return {
        'pending_orders_count': ahead_count,
        'queue_position': ahead_count + 1,
        'avg_prep_minutes': round(avg_prep, 1),
        'estimated_wait_minutes': wait_minutes,
        'estimated_pickup_time': est_pickup_dt.strftime('%I:%M %p').lstrip('0'),
        'load_level': load_level,
        'status_label': f'~{wait_minutes} min wait',
    }
