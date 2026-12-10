"""Views and REST APIs for cart, checkout, order tracking, and kitchen queue."""
import uuid
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsKitchenStaff, IsStudent, admin_required, staff_required, student_required
from .models import Order, PickupSlot
from .serializers import OrderSerializer, PickupSlotSerializer
from .services import (
    OrderValidationError,
    add_to_cart,
    clear_cart,
    get_cart_summary,
    get_queue_prediction,
    get_raw_cart,
    place_order,
    remove_from_cart,
    transition_order_status,
    update_cart_item,
)


# ---------------------------------------------------------------------------
# Student Views
# ---------------------------------------------------------------------------

@student_required
def student_cart_view(request):
    """Display shopping cart with server-verified prices and stock."""
    if request.method == 'POST':
        action = request.POST.get('action')
        item_id = request.POST.get('menu_item_id')
        try:
            if action == 'add':
                qty = int(request.POST.get('quantity', 1))
                add_to_cart(request.session, item_id, qty)
                messages.success(request, 'Item added to your cart.')
                next_url = request.POST.get('next')
                if next_url and next_url.startswith('/'):
                    return redirect(next_url)
            elif action == 'update':
                qty = int(request.POST.get('quantity', 1))
                update_cart_item(request.session, item_id, qty)
                messages.success(request, 'Cart updated.')
            elif action == 'remove':
                remove_from_cart(request.session, item_id)
                messages.info(request, 'Item removed from cart.')
            elif action == 'clear':
                clear_cart(request.session)
                messages.info(request, 'Cart cleared.')
        except OrderValidationError as exc:
            messages.error(request, str(exc))
        return redirect('orders:student_cart')

    cart = get_cart_summary(request.session)
    return render(request, 'student/cart.html', {'cart': cart})


@student_required
def student_checkout_view(request):
    """Checkout page with pickup slot selection and duplicate-submission guard."""
    cart = get_cart_summary(request.session)
    if not cart['items']:
        messages.warning(request, 'Your cart is empty. Add items from the menu first.')
        return redirect('menu:student_menu')

    slots = PickupSlot.objects.filter(is_active=True).order_by('start_time')

    if request.method == 'POST':
        pickup_slot_id = request.POST.get('pickup_slot_id')
        notes = request.POST.get('notes', '')
        idempotency_key = request.POST.get('idempotency_key', '').strip()

        if not pickup_slot_id or not str(pickup_slot_id).isdigit():
            messages.error(request, 'Please select a valid pickup slot.')
            return redirect('orders:student_checkout')

        raw_cart = get_raw_cart(request.session)
        try:
            order, created = place_order(
                user=request.user,
                items_qty_map=raw_cart,
                pickup_slot_id=int(pickup_slot_id),
                notes=notes,
                idempotency_key=idempotency_key or None,
            )
            clear_cart(request.session)
            request.session.pop('checkout_idempotency_key', None)
            if created:
                messages.success(
                    request,
                    f'Order placed! Your digital token is {order.unique_token}.',
                )
            return redirect('orders:student_order_confirmation', pk=order.pk)
        except OrderValidationError as exc:
            messages.error(request, str(exc))
            return redirect('orders:student_checkout')

    # Generate fresh idempotency key per checkout session if not already present
    idem_key = request.session.get('checkout_idempotency_key')
    if not idem_key:
        idem_key = uuid.uuid4().hex
        request.session['checkout_idempotency_key'] = idem_key

    queue_prediction = get_queue_prediction(cart_items=cart['items'])

    return render(
        request,
        'student/checkout.html',
        {
            'cart': cart,
            'slots': slots,
            'idempotency_key': idem_key,
            'queue_prediction': queue_prediction,
        },
    )


@student_required
def student_order_confirmation_view(request, pk):
    """Order confirmation ticket displaying digital token & pickup details."""
    order = get_object_or_404(
        Order.objects.select_related('pickup_slot', 'user').prefetch_related('items__menu_item'),
        pk=pk,
        user=request.user,
    )
    queue_prediction = get_queue_prediction(order=order)
    return render(
        request,
        'student/order_confirmation.html',
        {'order': order, 'queue_prediction': queue_prediction},
    )


@student_required
def student_order_track_view(request, pk):
    """Live-refreshing order tracking timeline for a student's own order."""
    order = get_object_or_404(
        Order.objects.select_related('pickup_slot', 'user').prefetch_related(
            'items__menu_item',
            'status_history__changed_by',
        ),
        pk=pk,
        user=request.user,
    )
    if request.method == 'POST' and request.POST.get('action') == 'cancel':
        try:
            transition_order_status(
                order_id=order.pk,
                new_status=Order.Status.CANCELLED,
                actor=request.user,
                note='Cancelled by student before acceptance.',
            )
            messages.info(request, f'Order {order.unique_token} has been cancelled.')
        except (OrderValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect('orders:student_order_track', pk=order.pk)

    queue_prediction = get_queue_prediction(order=order)
    return render(
        request,
        'student/order_track.html',
        {'order': order, 'queue_prediction': queue_prediction},
    )


@student_required
def student_my_orders_view(request):
    """Student My Orders & Order History page."""
    status_filter = request.GET.get('status', 'all')
    orders_qs = (
        Order.objects.filter(user=request.user)
        .select_related('pickup_slot')
        .prefetch_related('items__menu_item')
    )
    if status_filter == 'active':
        orders_qs = orders_qs.filter(
            status__in=[Order.Status.PLACED, Order.Status.ACCEPTED, Order.Status.PREPARING, Order.Status.READY]
        )
    elif status_filter in dict(Order.Status.choices):
        orders_qs = orders_qs.filter(status=status_filter)

    return render(
        request,
        'student/my_orders.html',
        {
            'orders': orders_qs,
            'status_filter': status_filter,
        },
    )


# ---------------------------------------------------------------------------
# Kitchen Staff Views
# ---------------------------------------------------------------------------

@staff_required
def kitchen_orders_view(request):
    """Kitchen incoming & active order queue with search and status filter."""
    if request.method == 'POST':
        order_id = request.POST.get('order_id')
        new_status = request.POST.get('new_status')
        note = request.POST.get('note', '')
        try:
            updated = transition_order_status(
                order_id=order_id,
                new_status=new_status,
                actor=request.user,
                note=note,
            )
            messages.success(
                request,
                f'Token {updated.unique_token} moved to {updated.status}.',
            )
        except (OrderValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect(request.POST.get('next') or 'orders:kitchen_orders')

    token_q = request.GET.get('token', '').strip()
    status_filter = request.GET.get('status', 'active').strip()

    orders_qs = Order.objects.select_related('user', 'pickup_slot').prefetch_related('items__menu_item')
    if token_q:
        orders_qs = orders_qs.filter(
            Q(unique_token__icontains=token_q) | Q(user__name__icontains=token_q)
        )
    if status_filter == 'active':
        orders_qs = orders_qs.filter(
            status__in=[Order.Status.PLACED, Order.Status.ACCEPTED, Order.Status.PREPARING, Order.Status.READY]
        )
    elif status_filter in dict(Order.Status.choices):
        orders_qs = orders_qs.filter(status=status_filter)

    orders_qs = orders_qs.order_by('pickup_slot__start_time', 'created_at')

    return render(
        request,
        'kitchen/orders.html',
        {
            'orders': orders_qs,
            'token_query': token_q,
            'status_filter': status_filter,
        },
    )


@staff_required
def kitchen_order_detail_view(request, pk):
    """Detailed kitchen view for a single order."""
    order = get_object_or_404(
        Order.objects.select_related('user', 'pickup_slot').prefetch_related(
            'items__menu_item',
            'status_history__changed_by',
        ),
        pk=pk,
    )
    return render(request, 'kitchen/order_detail.html', {'order': order})


@staff_required
def kitchen_history_view(request):
    """Kitchen completed and cancelled orders history."""
    token_q = request.GET.get('token', '').strip()
    orders_qs = (
        Order.objects.filter(status__in=[Order.Status.COMPLETED, Order.Status.CANCELLED])
        .select_related('user', 'pickup_slot')
        .prefetch_related('items__menu_item')
        .order_by('-updated_at')
    )
    if token_q:
        orders_qs = orders_qs.filter(
            Q(unique_token__icontains=token_q) | Q(user__name__icontains=token_q)
        )
    return render(
        request,
        'kitchen/history.html',
        {'orders': orders_qs[:100], 'token_query': token_q},
    )


# ---------------------------------------------------------------------------
# Admin Order Views
# ---------------------------------------------------------------------------

@admin_required
def admin_orders_view(request):
    """Admin view of all orders with search and status filters."""
    if request.method == 'POST':
        order_id = request.POST.get('order_id')
        new_status = request.POST.get('new_status')
        try:
            updated = transition_order_status(
                order_id=order_id,
                new_status=new_status,
                actor=request.user,
                note='Updated by Admin.',
            )
            messages.success(request, f'Order {updated.unique_token} updated to {updated.status}.')
        except (OrderValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect('orders:admin_orders')

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', 'all')
    orders_qs = Order.objects.select_related('user', 'pickup_slot').prefetch_related('items__menu_item')
    if q:
        orders_qs = orders_qs.filter(
            Q(unique_token__icontains=q)
            | Q(user__name__icontains=q)
            | Q(user__email__icontains=q)
        )
    if status_filter in dict(Order.Status.choices):
        orders_qs = orders_qs.filter(status=status_filter)

    return render(
        request,
        'admin/orders.html',
        {
            'orders': orders_qs[:200],
            'search_query': q,
            'status_filter': status_filter,
            'status_choices': Order.Status.choices,
        },
    )


@admin_required
def admin_order_detail_view(request, pk):
    order = get_object_or_404(
        Order.objects.select_related('user', 'pickup_slot').prefetch_related(
            'items__menu_item',
            'status_history__changed_by',
        ),
        pk=pk,
    )
    return render(request, 'admin/order_detail.html', {'order': order})


# ---------------------------------------------------------------------------
# REST API Views
# ---------------------------------------------------------------------------

def _serialize_cart(cart_summary):
    return {
        'item_count': cart_summary['item_count'],
        'total_amount': f"{cart_summary['total_amount']:.2f}",
        'has_unavailable': cart_summary['has_unavailable'],
        'items': [
            {
                'menu_item_id': entry['menu_item'].id,
                'name': entry['menu_item'].name,
                'unit_price': f"{entry['unit_price']:.2f}",
                'quantity': entry['quantity'],
                'subtotal': f"{entry['subtotal']:.2f}",
                'stock': entry['stock'],
                'is_orderable': entry['is_orderable'],
                'image_url': entry['menu_item'].image.url if entry['menu_item'].image else '',
            }
            for entry in cart_summary['items']
        ],
    }


class CartAPIView(APIView):
    """REST API for managing the student's session cart."""

    permission_classes = [IsStudent]

    def get(self, request):
        return Response(_serialize_cart(get_cart_summary(request.session)))

    def post(self, request):
        menu_item_id = request.data.get('menu_item_id')
        quantity = request.data.get('quantity', 1)
        try:
            summary = add_to_cart(request.session, menu_item_id, quantity)
            return Response(_serialize_cart(summary), status=status.HTTP_200_OK)
        except OrderValidationError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request):
        menu_item_id = request.data.get('menu_item_id')
        quantity = request.data.get('quantity', 1)
        try:
            summary = update_cart_item(request.session, menu_item_id, quantity)
            return Response(_serialize_cart(summary), status=status.HTTP_200_OK)
        except OrderValidationError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request):
        menu_item_id = request.data.get('menu_item_id') or request.query_params.get('menu_item_id')
        if menu_item_id:
            summary = remove_from_cart(request.session, menu_item_id)
        else:
            clear_cart(request.session)
            summary = get_cart_summary(request.session)
        return Response(_serialize_cart(summary), status=status.HTTP_200_OK)


class PickupSlotListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        slots = PickupSlot.objects.filter(is_active=True).order_by('start_time')
        return Response(PickupSlotSerializer(slots, many=True).data)


class OrderListCreateAPIView(APIView):
    """List orders (scoped by role) or create a new order atomically."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        qs = Order.objects.select_related('user', 'pickup_slot').prefetch_related(
            'items__menu_item',
            'status_history__changed_by',
        )
        if user.role == 'student':
            qs = qs.filter(user=user)
        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        return Response(OrderSerializer(qs[:100], many=True).data)

    def post(self, request):
        if request.user.role != 'student':
            return Response(
                {'detail': 'Only students can place orders.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        pickup_slot_id = request.data.get('pickup_slot_id')
        notes = request.data.get('notes', '')
        idempotency_key = request.data.get('idempotency_key')
        items_payload = request.data.get('items')

        if items_payload and isinstance(items_payload, list):
            items_qty_map = {}
            for row in items_payload:
                if isinstance(row, dict) and 'menu_item_id' in row and 'quantity' in row:
                    items_qty_map[int(row['menu_item_id'])] = row['quantity']
        else:
            items_qty_map = get_raw_cart(request.session)

        if not pickup_slot_id:
            return Response({'detail': 'pickup_slot_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            order, created = place_order(
                user=request.user,
                items_qty_map=items_qty_map,
                pickup_slot_id=int(pickup_slot_id),
                notes=notes,
                idempotency_key=idempotency_key,
            )
            if not items_payload:
                clear_cart(request.session)
            return Response(
                OrderSerializer(order).data,
                status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
            )
        except (OrderValidationError, ValueError, TypeError) as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class OrderDetailAPIView(APIView):
    """Retrieve an order. Students can only access their own orders."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        order = get_object_or_404(
            Order.objects.select_related('user', 'pickup_slot').prefetch_related(
                'items__menu_item',
                'status_history__changed_by',
            ),
            pk=pk,
        )
        is_staff = request.user.role in ('staff', 'admin') or request.user.is_superuser
        if not is_staff and order.user_id != request.user.id:
            return Response({'detail': 'You do not have permission to view this order.'}, status=status.HTTP_403_FORBIDDEN)
        return Response(OrderSerializer(order).data)


class OrderStatusUpdateAPIView(APIView):
    """Update order status with strict state-machine and role checks."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        return self._update(request, pk)

    def patch(self, request, pk):
        return self._update(request, pk)

    def _update(self, request, pk):
        new_status = request.data.get('status')
        note = request.data.get('note', '')
        if not new_status:
            return Response({'detail': 'status field is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            order = transition_order_status(
                order_id=pk,
                new_status=new_status,
                actor=request.user,
                note=note,
            )
            return Response(OrderSerializer(order).data)
        except PermissionDenied as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except OrderValidationError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class KitchenQueueAPIView(APIView):
    """Live kitchen queue JSON endpoint for auto-refresh polling."""

    permission_classes = [IsKitchenStaff]

    def get(self, request):
        token_q = request.query_params.get('token', '').strip()
        status_filter = request.query_params.get('status', 'active').strip()

        qs = Order.objects.select_related('user', 'pickup_slot').prefetch_related(
            'items__menu_item',
            'status_history__changed_by',
        )
        if token_q:
            qs = qs.filter(Q(unique_token__icontains=token_q) | Q(user__name__icontains=token_q))
        if status_filter == 'active':
            qs = qs.filter(
                status__in=[Order.Status.PLACED, Order.Status.ACCEPTED, Order.Status.PREPARING, Order.Status.READY]
            )
        elif status_filter in dict(Order.Status.choices):
            qs = qs.filter(status=status_filter)

        qs = qs.order_by('pickup_slot__start_time', 'created_at')
        counts = {
            'placed': Order.objects.filter(status=Order.Status.PLACED).count(),
            'accepted': Order.objects.filter(status=Order.Status.ACCEPTED).count(),
            'preparing': Order.objects.filter(status=Order.Status.PREPARING).count(),
            'ready': Order.objects.filter(status=Order.Status.READY).count(),
        }
        return Response({'counts': counts, 'orders': OrderSerializer(qs, many=True).data})
