from django.urls import path
from . import views

app_name = 'analytics'

urlpatterns = [
    path('canteen-admin/analytics/', views.admin_analytics_view, name='admin_analytics'),
    path('canteen-admin/analytics/export/orders-csv/', views.export_orders_csv_view, name='export_orders_csv'),
    path('canteen-admin/analytics/export/sales-csv/', views.export_sales_summary_csv_view, name='export_sales_csv'),
    path('api/analytics/summary/', views.AnalyticsSummaryAPIView.as_view(), name='api_summary'),
]
