from django.urls import path
from . import views

app_name = 'menu'

urlpatterns = [
    path('student/menu/', views.student_menu_view, name='student_menu'),
    path('student/menu/<int:pk>/', views.student_item_detail_view, name='student_item_detail'),
    # API endpoints
    path('api/menu/categories/', views.CategoryListCreateAPIView.as_view(), name='api_categories'),
    path('api/menu/items/', views.MenuItemListCreateAPIView.as_view(), name='api_items'),
    path('api/menu/items/<int:pk>/', views.MenuItemDetailAPIView.as_view(), name='api_item_detail'),
]
