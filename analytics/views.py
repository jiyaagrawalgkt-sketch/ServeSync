"""Views, API endpoints, and downloadable CSV reports for analytics."""
import csv
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsCanteenAdmin, admin_required
from orders.models import Order
from .services import (
    get_category_sales,
    get_daily_analytics,
    get_food_waste_intelligence,
    get_overview_metrics,
    get_popular_items,
    get_slot_utilization,
    get_status_breakdown,
    get_weekly_analytics,
)


@admin_required
def admin_analytics_view(request):
    """Comprehensive admin analytics and reports page."""
    metrics = get_overview_metrics()
    daily = get_daily_analytics(days=7)
    weekly = get_weekly_analytics(weeks=6)
    popular_items = get_popular_items(limit=8)
    status_breakdown = get_status_breakdown()
    category_sales = get_category_sales()
    slot_utilization = get_slot_utilization()
    waste_intel = get_food_waste_intelligence(days=14, limit=12)

    return render(
        request,
        'admin/analytics.html',
        {
            'metrics': metrics,
            'daily_json': daily,
            'weekly_json': weekly,
            'popular_items': popular_items,
            'status_breakdown_json': status_breakdown,
            'category_sales': category_sales,
            'slot_utilization': slot_utilization,
            'waste_intel': waste_intel,
        },
    )


class AnalyticsSummaryAPIView(APIView):
    """JSON endpoint returning live analytics data for Chart.js."""

    permission_classes = [IsCanteenAdmin]

    def get(self, request):
        days = int(request.query_params.get('days', 7))
        days = max(3, min(days, 30))
        metrics = get_overview_metrics()
        return Response(
            {
                'metrics': {
                    **metrics,
                    'total_revenue': float(metrics['total_revenue']),
                    'today_revenue': float(metrics['today_revenue']),
                },
                'daily': get_daily_analytics(days=days),
                'weekly': get_weekly_analytics(weeks=6),
                'popular_items': [
                    {
                        'name': item['menu_item__name'],
                        'category': item['menu_item__category__name'],
                        'total_qty': item['total_qty'],
                        'total_revenue': float(item['total_revenue'] or 0),
                    }
                    for item in get_popular_items(limit=8)
                ],
                'status_breakdown': get_status_breakdown(),
                'waste_intelligence': {
                    k: (float(v) if k == 'potential_waste_value' else v)
                    for k, v in get_food_waste_intelligence(days=14, limit=6).items()
                    if k != 'low_demand_items'
                },
            }
        )


@admin_required
def export_orders_csv_view(request):
    """Downloadable CSV report of all orders."""
    timestamp = timezone.localtime().strftime('%Y%m%d_%H%M')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="lnct_canteen_orders_{timestamp}.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'Token',
        'Student Name',
        'Student Email',
        'Enrollment No',
        'Status',
        'Pickup Slot',
        'Total Amount (INR)',
        'Items',
        'Created At',
    ])

    orders = Order.objects.select_related('user', 'pickup_slot').prefetch_related('items__menu_item').all()
    for order in orders:
        items_str = '; '.join(f'{oi.quantity}x {oi.menu_item.name} (₹{oi.price_at_purchase})' for oi in order.items.all())
        writer.writerow([
            order.unique_token,
            order.user.name,
            order.user.email,
            order.user.enrollment_number,
            order.status,
            order.pickup_slot.label,
            f'{order.total_amount:.2f}',
            items_str,
            timezone.localtime(order.created_at).strftime('%Y-%m-%d %H:%M:%S'),
        ])

    return response


@admin_required
def export_sales_summary_csv_view(request):
    """Downloadable CSV report of item-wise sales summary."""
    timestamp = timezone.localtime().strftime('%Y%m%d_%H%M')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="lnct_canteen_item_sales_{timestamp}.csv"'

    writer = csv.writer(response)
    writer.writerow(['Menu Item', 'Category', 'Units Sold', 'Total Revenue (INR)'])

    for row in get_popular_items(limit=100):
        writer.writerow([
            row['menu_item__name'],
            row['menu_item__category__name'],
            row['total_qty'],
            f"{row['total_revenue'] or 0:.2f}",
        ])

    return response
