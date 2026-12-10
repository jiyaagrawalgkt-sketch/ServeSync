from django.urls import path
from . import views

app_name = 'inventory'

urlpatterns = [
    path('kitchen/inventory/', views.kitchen_inventory_view, name='kitchen_inventory'),
    path('canteen-admin/inventory/', views.admin_inventory_view, name='admin_inventory'),
    # API endpoints
    path('api/inventory/', views.InventoryListAPIView.as_view(), name='api_inventory_list'),
    path('api/inventory/<int:pk>/', views.InventoryUpdateAPIView.as_view(), name='api_inventory_update'),
]
