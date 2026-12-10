from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    # Student views
    path('student/cart/', views.student_cart_view, name='student_cart'),
    path('student/checkout/', views.student_checkout_view, name='student_checkout'),
    path('student/orders/', views.student_my_orders_view, name='student_my_orders'),
    path('student/orders/<int:pk>/confirmation/', views.student_order_confirmation_view, name='student_order_confirmation'),
    path('student/orders/<int:pk>/track/', views.student_order_track_view, name='student_order_track'),
    # Kitchen views
    path('kitchen/orders/', views.kitchen_orders_view, name='kitchen_orders'),
    path('kitchen/orders/<int:pk>/', views.kitchen_order_detail_view, name='kitchen_order_detail'),
    path('kitchen/history/', views.kitchen_history_view, name='kitchen_history'),
    # Admin views
    path('canteen-admin/orders/', views.admin_orders_view, name='admin_orders'),
    path('canteen-admin/orders/<int:pk>/', views.admin_order_detail_view, name='admin_order_detail'),
    # REST APIs
    path('api/orders/cart/', views.CartAPIView.as_view(), name='api_cart'),
    path('api/orders/pickup-slots/', views.PickupSlotListAPIView.as_view(), name='api_pickup_slots'),
    path('api/orders/kitchen-queue/', views.KitchenQueueAPIView.as_view(), name='api_kitchen_queue'),
    path('api/orders/', views.OrderListCreateAPIView.as_view(), name='api_orders'),
    path('api/orders/<int:pk>/', views.OrderDetailAPIView.as_view(), name='api_order_detail'),
    path('api/orders/<int:pk>/status/', views.OrderStatusUpdateAPIView.as_view(), name='api_order_status'),
]
