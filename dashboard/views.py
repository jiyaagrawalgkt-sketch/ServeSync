"""Views for Student, Kitchen Staff, and Admin dashboards and management panels."""
from decimal import Decimal
from django.contrib import messages
from django.db.models import Count, F, ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.forms import StaffCreateForm
from accounts.models import User
from accounts.permissions import admin_required, staff_required, student_required
from analytics.services import (
    get_daily_analytics,
    get_food_waste_intelligence,
    get_overview_metrics,
    get_popular_items,
    get_status_breakdown,
    get_student_spending_insights,
)
from inventory.models import Inventory
from menu.forms import CategoryForm, MenuItemForm
from menu.models import Category, MenuItem
from orders.models import Order, PickupSlot
from orders.services import get_queue_prediction
from .forms import PickupSlotForm


# ---------------------------------------------------------------------------
# Student Dashboard
# ---------------------------------------------------------------------------

@student_required
def student_dashboard_view(request):
    """Student home dashboard with real DB stats, queue prediction, spending insights, and menu."""
    budget_session_key = f'ss_weekly_budget_{request.user.pk}'
    if request.method == 'POST' and request.POST.get('action') == 'update_budget':
        raw_budget = request.POST.get('weekly_budget', '').strip()
        try:
            new_budget = Decimal(raw_budget)
            if new_budget < Decimal('50') or new_budget > Decimal('50000'):
                messages.error(request, 'Weekly budget must be between ₹50 and ₹50,000.')
            else:
                request.session[budget_session_key] = str(new_budget.quantize(Decimal('0.01')))
                request.session.modified = True
                messages.success(request, f'Weekly budget updated to ₹{new_budget:.0f}.')
        except Exception:
            messages.error(request, 'Please enter a valid numeric budget amount.')
        return redirect('dashboard:student_dashboard')

    weekly_budget = Decimal(str(request.session.get(budget_session_key, '500.00')))

    user_orders = Order.objects.filter(user=request.user).select_related('pickup_slot').prefetch_related('items__menu_item')
    active_orders = list(
        user_orders.filter(
            status__in=[Order.Status.PLACED, Order.Status.ACCEPTED, Order.Status.PREPARING, Order.Status.READY]
        )
    )
    for order in active_orders:
        order.queue_prediction = get_queue_prediction(order=order)

    completed_count = user_orders.filter(status=Order.Status.COMPLETED).count()
    total_spent = (
        user_orders.exclude(status=Order.Status.CANCELLED).aggregate(total=Sum('total_amount'))['total']
        or Decimal('0.00')
    )

    queue_prediction = get_queue_prediction()
    spending_insights = get_student_spending_insights(request.user, weekly_budget=weekly_budget)

    categories = Category.objects.annotate(item_count=Count('items'))[:6]
    featured_items = MenuItem.objects.select_related('category', 'inventory').filter(
        available=True, inventory__quantity__gt=0
    )[:8]
    active_slots = PickupSlot.objects.filter(is_active=True).order_by('start_time')

    return render(
        request,
        'student/dashboard.html',
        {
            'active_orders': active_orders,
            'active_order_count': len(active_orders),
            'completed_count': completed_count,
            'total_orders_count': user_orders.count(),
            'total_spent': total_spent,
            'queue_prediction': queue_prediction,
            'spending_insights': spending_insights,
            'spending_chart_json': spending_insights['daily_chart'],
            'categories': categories,
            'featured_items': featured_items,
            'active_slots': active_slots,
        },
    )


# ---------------------------------------------------------------------------
# Kitchen Staff Dashboard
# ---------------------------------------------------------------------------

@staff_required
def kitchen_dashboard_view(request):
    """Kitchen staff operations dashboard with prominent new orders and live queue."""
    today = timezone.localdate()
    active_qs = (
        Order.objects.filter(
            status__in=[
                Order.Status.PLACED,
                Order.Status.ACCEPTED,
                Order.Status.PREPARING,
                Order.Status.READY,
            ]
        )
        .select_related('user', 'pickup_slot')
        .prefetch_related('items__menu_item')
        .order_by('pickup_slot__start_time', 'created_at')
    )

    new_orders = [o for o in active_qs if o.status == Order.Status.PLACED]
    in_progress_orders = [o for o in active_qs if o.status in (Order.Status.ACCEPTED, Order.Status.PREPARING)]
    ready_orders = [o for o in active_qs if o.status == Order.Status.READY]

    completed_today = Order.objects.filter(
        status=Order.Status.COMPLETED,
        updated_at__date=today,
    ).count()

    low_stock_items = Inventory.objects.select_related('menu_item').filter(
        Q(quantity=0) | Q(quantity__lte=F('low_stock_threshold'))
    )[:6]

    return render(
        request,
        'kitchen/dashboard.html',
        {
            'new_orders': new_orders,
            'in_progress_orders': in_progress_orders,
            'ready_orders': ready_orders,
            'counts': {
                'placed': len(new_orders),
                'accepted': sum(1 for o in in_progress_orders if o.status == Order.Status.ACCEPTED),
                'preparing': sum(1 for o in in_progress_orders if o.status == Order.Status.PREPARING),
                'ready': len(ready_orders),
                'completed_today': completed_today,
            },
            'low_stock_items': low_stock_items,
            'queue_prediction': get_queue_prediction(),
        },
    )


# ---------------------------------------------------------------------------
# Admin Dashboard & Management Views
# ---------------------------------------------------------------------------

@admin_required
def admin_dashboard_view(request):
    """Admin overview dashboard connected to live PostgreSQL analytics."""
    metrics = get_overview_metrics()
    daily = get_daily_analytics(days=7)
    popular_items = get_popular_items(limit=6)
    status_breakdown = get_status_breakdown()
    recent_orders = (
        Order.objects.select_related('user', 'pickup_slot')
        .prefetch_related('items__menu_item')[:8]
    )
    low_stock = Inventory.objects.select_related('menu_item').filter(
        Q(quantity=0) | Q(quantity__lte=F('low_stock_threshold'))
    )[:6]
    waste_intel = get_food_waste_intelligence(days=14, limit=5)

    return render(
        request,
        'admin/dashboard.html',
        {
            'metrics': metrics,
            'daily_json': daily,
            'popular_items': popular_items,
            'status_breakdown_json': status_breakdown,
            'recent_orders': recent_orders,
            'low_stock': low_stock,
            'waste_intel': waste_intel,
        },
    )


@admin_required
def admin_users_view(request):
    """View all registered students and toggle account status."""
    if request.method == 'POST':
        user_id = request.POST.get('user_id')
        target = get_object_or_404(User, pk=user_id, role=User.Role.STUDENT)
        target.is_active = not target.is_active
        target.save(update_fields=['is_active'])
        messages.success(
            request,
            f'Student {target.name} {"activated" if target.is_active else "deactivated"}.',
        )
        return redirect('dashboard:admin_users')

    q = request.GET.get('q', '').strip()
    students = User.objects.filter(role=User.Role.STUDENT).annotate(
        order_count=Count('orders'),
        total_spent=Sum('orders__total_amount'),
    )
    if q:
        students = students.filter(
            Q(name__icontains=q) | Q(email__icontains=q) | Q(enrollment_number__icontains=q)
        )

    return render(
        request,
        'admin/users.html',
        {'students': students, 'search_query': q},
    )


@admin_required
def admin_staff_view(request):
    """Manage kitchen staff and admin accounts."""
    form = StaffCreateForm()

    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'toggle':
            staff_id = request.POST.get('user_id')
            target = get_object_or_404(User, pk=staff_id)
            if target.pk == request.user.pk:
                messages.error(request, 'You cannot deactivate your own active admin account.')
            else:
                target.is_active = not target.is_active
                target.save(update_fields=['is_active'])
                messages.success(
                    request,
                    f'{target.name} {"activated" if target.is_active else "deactivated"}.',
                )
            return redirect('dashboard:admin_staff')
        elif action == 'create':
            form = StaffCreateForm(request.POST)
            if form.is_valid():
                new_staff = form.save()
                messages.success(request, f'{new_staff.get_role_display()} account created for {new_staff.name}.')
                return redirect('dashboard:admin_staff')

    staff_users = User.objects.filter(role__in=[User.Role.STAFF, User.Role.ADMIN]).order_by('role', '-created_at')
    return render(
        request,
        'admin/staff.html',
        {'staff_users': staff_users, 'form': form},
    )


@admin_required
def admin_menu_view(request):
    """Admin menu management: list, search, add, and delete food items."""
    form = MenuItemForm()

    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'create':
            form = MenuItemForm(request.POST, request.FILES)
            if form.is_valid():
                item = form.save()
                initial_stock = form.cleaned_data.get('initial_stock')
                if initial_stock is not None:
                    inv, _ = Inventory.objects.get_or_create(menu_item=item)
                    inv.quantity = initial_stock
                    inv.availability_status = item.available and initial_stock > 0
                    inv.save()
                messages.success(request, f'Added "{item.name}" to the menu.')
                return redirect('dashboard:admin_menu')
        elif action == 'delete':
            item_id = request.POST.get('item_id')
            item = get_object_or_404(MenuItem, pk=item_id)
            try:
                name = item.name
                item.delete()
                messages.success(request, f'Deleted "{name}" from menu.')
            except ProtectedError:
                inv = getattr(item, 'inventory', None)
                if inv:
                    inv.availability_status = False
                    inv.save()
                else:
                    item.available = False
                    item.save(update_fields=['available'])
                messages.warning(
                    request,
                    f'"{item.name}" has historical order records and cannot be deleted. It has been marked unavailable instead.',
                )
            return redirect('dashboard:admin_menu')

    q = request.GET.get('q', '').strip()
    cat = request.GET.get('category', '').strip()
    items = MenuItem.objects.select_related('category', 'inventory').all()
    if q:
        items = items.filter(Q(name__icontains=q) | Q(description__icontains=q))
    if cat.isdigit():
        items = items.filter(category_id=int(cat))

    categories = Category.objects.all()
    return render(
        request,
        'admin/menu_manage.html',
        {
            'items': items,
            'categories': categories,
            'form': form,
            'search_query': q,
            'selected_category': cat,
        },
    )


@admin_required
def admin_menu_edit_view(request, pk):
    """Edit an existing menu item (price, image, description, category, availability)."""
    item = get_object_or_404(MenuItem.objects.select_related('inventory'), pk=pk)
    initial_stock = item.stock_quantity

    if request.method == 'POST':
        form = MenuItemForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            updated_item = form.save()
            new_stock = form.cleaned_data.get('initial_stock')
            inv, _ = Inventory.objects.get_or_create(menu_item=updated_item)
            if new_stock is not None:
                inv.quantity = new_stock
            inv.availability_status = updated_item.available and inv.quantity > 0
            inv.save()
            messages.success(request, f'Updated "{updated_item.name}" successfully.')
            return redirect('dashboard:admin_menu')
    else:
        form = MenuItemForm(instance=item, initial={'initial_stock': initial_stock})

    return render(request, 'admin/menu_edit.html', {'form': form, 'item': item})


@admin_required
def admin_categories_view(request):
    """Admin category management: create, update, and delete food categories."""
    form = CategoryForm()

    if request.method == 'POST':
        action = request.POST.get('action', 'create')
        if action == 'create':
            form = CategoryForm(request.POST)
            if form.is_valid():
                cat = form.save()
                messages.success(request, f'Category "{cat.name}" created.')
                return redirect('dashboard:admin_categories')
        elif action == 'update':
            cat = get_object_or_404(Category, pk=request.POST.get('category_id'))
            edit_form = CategoryForm(request.POST, instance=cat)
            if edit_form.is_valid():
                edit_form.save()
                messages.success(request, f'Category "{cat.name}" updated.')
            else:
                messages.error(request, 'Could not update category. Check that the name is unique.')
            return redirect('dashboard:admin_categories')
        elif action == 'delete':
            cat = get_object_or_404(Category, pk=request.POST.get('category_id'))
            try:
                name = cat.name
                cat.delete()
                messages.success(request, f'Category "{name}" deleted.')
            except ProtectedError:
                messages.error(
                    request,
                    f'Cannot delete "{cat.name}" because menu items are assigned to it.',
                )
            return redirect('dashboard:admin_categories')

    categories = Category.objects.annotate(item_count=Count('items')).order_by('name')
    return render(
        request,
        'admin/categories.html',
        {'categories': categories, 'form': form},
    )


@admin_required
def admin_settings_view(request):
    """Admin settings page for managing pickup slots and daily slot resets."""
    form = PickupSlotForm()

    if request.method == 'POST':
        action = request.POST.get('action', 'create_slot')
        if action == 'create_slot':
            form = PickupSlotForm(request.POST)
            if form.is_valid():
                slot = form.save()
                messages.success(request, f'Pickup slot {slot.label} created.')
                return redirect('dashboard:admin_settings')
        elif action == 'toggle_slot':
            slot = get_object_or_404(PickupSlot, pk=request.POST.get('slot_id'))
            slot.is_active = not slot.is_active
            slot.save(update_fields=['is_active'])
            messages.success(request, f'Slot {slot.label} {"activated" if slot.is_active else "paused"}.')
            return redirect('dashboard:admin_settings')
        elif action == 'update_capacity':
            slot = get_object_or_404(PickupSlot, pk=request.POST.get('slot_id'))
            try:
                new_cap = int(request.POST.get('capacity', slot.capacity))
                if new_cap < slot.booked_count:
                    messages.error(
                        request,
                        f'Capacity cannot be lower than already booked count ({slot.booked_count}).',
                    )
                else:
                    slot.capacity = new_cap
                    slot.save(update_fields=['capacity'])
                    messages.success(request, f'Updated capacity for {slot.label} to {new_cap}.')
            except (TypeError, ValueError):
                messages.error(request, 'Invalid capacity number.')
            return redirect('dashboard:admin_settings')
        elif action == 'reset_bookings':
            PickupSlot.objects.all().update(booked_count=0)
            messages.success(request, 'All pickup slot booking counts have been reset to 0 for a new day.')
            return redirect('dashboard:admin_settings')

    slots = PickupSlot.objects.all().order_by('start_time')
    return render(
        request,
        'admin/settings.html',
        {'slots': slots, 'form': form},
    )
