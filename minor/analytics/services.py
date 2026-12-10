"""Database-backed analytics aggregations for Admin Dashboard and Reports."""
import math
from datetime import timedelta
from decimal import Decimal
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone

from accounts.models import User
from inventory.models import Inventory
from menu.models import MenuItem
from orders.models import Order, OrderItem, PickupSlot


def get_overview_metrics():
    """Compute real-time KPI metrics from database."""
    today = timezone.localdate()
    orders_qs = Order.objects.all()

    total_orders = orders_qs.count()
    pending_orders = orders_qs.filter(
        status__in=[
            Order.Status.PLACED,
            Order.Status.ACCEPTED,
            Order.Status.PREPARING,
            Order.Status.READY,
        ]
    ).count()
    completed_orders = orders_qs.filter(status=Order.Status.COMPLETED).count()
    cancelled_orders = orders_qs.filter(status=Order.Status.CANCELLED).count()

    revenue_agg = orders_qs.exclude(status=Order.Status.CANCELLED).aggregate(
        total=Sum('total_amount')
    )
    total_revenue = revenue_agg['total'] or Decimal('0.00')

    today_qs = orders_qs.filter(created_at__date=today)
    today_orders = today_qs.count()
    today_revenue = (
        today_qs.exclude(status=Order.Status.CANCELLED).aggregate(total=Sum('total_amount'))['total']
        or Decimal('0.00')
    )

    total_students = User.objects.filter(role=User.Role.STUDENT).count()
    total_staff = User.objects.filter(role=User.Role.STAFF).count()
    total_menu_items = MenuItem.objects.count()
    available_items = MenuItem.objects.filter(available=True).count()
    unavailable_items = MenuItem.objects.filter(available=False).count()
    low_stock_items = Inventory.objects.filter(quantity__gt=0, quantity__lte=F('low_stock_threshold')).count()

    return {
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'completed_orders': completed_orders,
        'cancelled_orders': cancelled_orders,
        'total_revenue': total_revenue,
        'today_orders': today_orders,
        'today_revenue': today_revenue,
        'total_students': total_students,
        'total_staff': total_staff,
        'total_menu_items': total_menu_items,
        'available_items': available_items,
        'unavailable_items': unavailable_items,
        'low_stock_items': low_stock_items,
    }


def get_daily_analytics(days=7):
    """Return daily order count and revenue for the last `days` days."""
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)

    rows = (
        Order.objects.filter(created_at__date__gte=start_date)
        .exclude(status=Order.Status.CANCELLED)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(order_count=Count('id'), revenue=Sum('total_amount'))
        .order_by('day')
    )
    row_map = {r['day']: r for r in rows}

    labels = []
    counts = []
    revenues = []
    for offset in range(days):
        d = start_date + timedelta(days=offset)
        entry = row_map.get(d)
        labels.append(d.strftime('%d %b'))
        counts.append(entry['order_count'] if entry else 0)
        revenues.append(float(entry['revenue']) if entry and entry['revenue'] else 0.0)

    return {'labels': labels, 'order_counts': counts, 'revenues': revenues}


def get_weekly_analytics(weeks=6):
    """Return weekly order count and revenue for the last `weeks` weeks."""
    today = timezone.localdate()
    start_date = today - timedelta(weeks=weeks)

    rows = (
        Order.objects.filter(created_at__date__gte=start_date)
        .exclude(status=Order.Status.CANCELLED)
        .annotate(week=TruncWeek('created_at'))
        .values('week')
        .annotate(order_count=Count('id'), revenue=Sum('total_amount'))
        .order_by('week')
    )

    labels = []
    counts = []
    revenues = []
    for r in rows:
        week_dt = r['week']
        labels.append(week_dt.strftime('Wk %d %b') if week_dt else 'Unknown')
        counts.append(r['order_count'])
        revenues.append(float(r['revenue'] or 0))

    return {'labels': labels, 'order_counts': counts, 'revenues': revenues}


def get_popular_items(limit=8):
    """Top ordered menu items excluding cancelled orders."""
    rows = (
        OrderItem.objects.exclude(order__status=Order.Status.CANCELLED)
        .values('menu_item__id', 'menu_item__name', 'menu_item__category__name')
        .annotate(
            total_qty=Sum('quantity'),
            total_revenue=Sum(F('quantity') * F('price_at_purchase')),
        )
        .order_by('-total_qty')[:limit]
    )
    return list(rows)


def get_status_breakdown():
    """Count of orders grouped by current status."""
    rows = Order.objects.values('status').annotate(count=Count('id')).order_by('status')
    return {r['status']: r['count'] for r in rows}


def get_category_sales():
    """Sales grouped by food category."""
    rows = (
        OrderItem.objects.exclude(order__status=Order.Status.CANCELLED)
        .values('menu_item__category__name')
        .annotate(
            total_qty=Sum('quantity'),
            total_revenue=Sum(F('quantity') * F('price_at_purchase')),
        )
        .order_by('-total_revenue')
    )
    return list(rows)


def get_slot_utilization():
    """Pickup slot capacity vs bookings."""
    slots = PickupSlot.objects.filter(is_active=True).order_by('start_time')
    return [
        {
            'label': s.label,
            'capacity': s.capacity,
            'booked_count': s.booked_count,
            'utilization_pct': round((s.booked_count / s.capacity) * 100, 1) if s.capacity else 0,
        }
        for s in slots
    ]


def get_food_waste_intelligence(days=14, limit=8):
    """
    Analyze historical orders vs current inventory to flag low-demand / overstocked
    food items and recommend next-day preparation quantities.
    """
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)

    recent_orders = Order.objects.filter(created_at__date__gte=start_date).exclude(
        status=Order.Status.CANCELLED
    )
    active_days = (
        recent_orders.annotate(day=TruncDate('created_at'))
        .values('day')
        .distinct()
        .count()
    )
    span_days = max(1, active_days)

    sales_rows = (
        OrderItem.objects.filter(order__created_at__date__gte=start_date)
        .exclude(order__status=Order.Status.CANCELLED)
        .values('menu_item_id')
        .annotate(total_sold=Sum('quantity'), order_count=Count('order_id', distinct=True))
    )
    sales_map = {row['menu_item_id']: row for row in sales_rows}

    items = MenuItem.objects.select_related('category', 'inventory').all()
    analyzed = []
    high_risk_count = 0
    moderate_risk_count = 0
    total_surplus_units = 0
    potential_waste_value = Decimal('0.00')

    for item in items:
        sale = sales_map.get(item.id, {})
        total_sold = int(sale.get('total_sold') or 0)
        avg_daily = round(total_sold / span_days, 1)
        current_stock = item.stock_quantity

        if avg_daily == 0:
            recommended_prep = max(3, min(8, math.ceil(current_stock * 0.4))) if current_stock > 0 else 5
        else:
            recommended_prep = max(5, math.ceil(avg_daily * 1.15))

        surplus_units = max(0, current_stock - recommended_prep)

        if (total_sold == 0 and current_stock >= 8) or (current_stock >= max(10, recommended_prep * 2)):
            risk_level = 'High Waste Risk'
            badge_class = 'danger'
            high_risk_count += 1
        elif surplus_units >= 4 and current_stock > recommended_prep * 1.3:
            risk_level = 'Moderate Risk'
            badge_class = 'warning'
            moderate_risk_count += 1
        elif total_sold == 0:
            risk_level = 'Low Demand'
            badge_class = 'info'
        else:
            risk_level = 'Balanced'
            badge_class = 'success'

        if surplus_units > 0:
            total_surplus_units += surplus_units
            potential_waste_value += item.price * surplus_units

        if total_sold == 0 and current_stock > 0:
            suggestion = f'Zero recent orders with {current_stock} in stock — cap tomorrow at {recommended_prep} units.'
        elif surplus_units > 0:
            suggestion = f'Reduce tomorrow prep to {recommended_prep} units (-{surplus_units} surplus vs {avg_daily}/day demand).'
        else:
            suggestion = f'Keep tomorrow prep around {recommended_prep} units based on {avg_daily}/day demand.'

        analyzed.append(
            {
                'item_id': item.id,
                'name': item.name,
                'category': item.category.name,
                'price': item.price,
                'total_sold': total_sold,
                'avg_daily_demand': avg_daily,
                'current_stock': current_stock,
                'recommended_prep': recommended_prep,
                'surplus_units': surplus_units,
                'risk_level': risk_level,
                'badge_class': badge_class,
                'suggestion': suggestion,
            }
        )

    # Prioritize low-demand & overstocked items first
    risk_priority = {'High Waste Risk': 0, 'Moderate Risk': 1, 'Low Demand': 2, 'Balanced': 3}
    analyzed.sort(key=lambda r: (risk_priority.get(r['risk_level'], 9), -r['surplus_units'], r['total_sold']))

    low_demand_items = [
        r for r in analyzed if r['risk_level'] in ('High Waste Risk', 'Moderate Risk', 'Low Demand')
    ][:limit]
    if not low_demand_items:
        low_demand_items = analyzed[:limit]

    return {
        'low_demand_items': low_demand_items,
        'all_items_count': len(analyzed),
        'high_risk_count': high_risk_count,
        'moderate_risk_count': moderate_risk_count,
        'total_surplus_units': total_surplus_units,
        'potential_waste_value': potential_waste_value,
        'analysis_days': days,
        'active_days': span_days,
    }


def get_student_spending_insights(user, weekly_budget=Decimal('500.00'), days=7):
    """
    Compute weekly spending summary, remaining budget, top category,
    and daily chart series for a student from their non-cancelled orders.
    """
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)

    try:
        budget = Decimal(str(weekly_budget))
        if budget <= 0:
            budget = Decimal('500.00')
    except Exception:
        budget = Decimal('500.00')

    weekly_qs = Order.objects.filter(
        user=user,
        created_at__date__gte=start_date,
    ).exclude(status=Order.Status.CANCELLED)

    weekly_orders = weekly_qs.count()
    weekly_spent = weekly_qs.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    avg_order_value = (weekly_spent / weekly_orders).quantize(Decimal('0.01')) if weekly_orders else Decimal('0.00')

    remaining_raw = budget - weekly_spent
    is_over_budget = remaining_raw < Decimal('0.00')
    remaining_budget = max(Decimal('0.00'), remaining_raw)
    over_budget_amount = max(Decimal('0.00'), -remaining_raw)
    utilization_pct = min(100.0, round(float((weekly_spent / budget) * 100), 1)) if budget > 0 else 0.0

    daily_rows = (
        weekly_qs.annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(spent=Sum('total_amount'), orders=Count('id'))
        .order_by('day')
    )
    daily_map = {r['day']: r for r in daily_rows}

    labels = []
    amounts = []
    order_counts = []
    for offset in range(days):
        d = start_date + timedelta(days=offset)
        entry = daily_map.get(d)
        labels.append(d.strftime('%a %d'))
        amounts.append(float(entry['spent']) if entry and entry['spent'] else 0.0)
        order_counts.append(entry['orders'] if entry else 0)

    top_cat_row = (
        OrderItem.objects.filter(
            order__user=user,
            order__created_at__date__gte=start_date,
        )
        .exclude(order__status=Order.Status.CANCELLED)
        .values('menu_item__category__name')
        .annotate(cat_spend=Sum(F('quantity') * F('price_at_purchase')))
        .order_by('-cat_spend')
        .first()
    )
    top_category = top_cat_row['menu_item__category__name'] if top_cat_row else 'No orders this week'

    return {
        'weekly_spent': weekly_spent,
        'weekly_budget': budget,
        'remaining_budget': remaining_budget,
        'over_budget_amount': over_budget_amount,
        'is_over_budget': is_over_budget,
        'utilization_pct': utilization_pct,
        'weekly_orders': weekly_orders,
        'avg_order_value': avg_order_value,
        'top_category': top_category,
        'daily_chart': {
            'labels': labels,
            'amounts': amounts,
            'order_counts': order_counts,
        },
    }
