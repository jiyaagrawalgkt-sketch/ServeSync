from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    # Student
    path('student/dashboard/', views.student_dashboard_view, name='student_dashboard'),
    # Kitchen Staff
    path('kitchen/dashboard/', views.kitchen_dashboard_view, name='kitchen_dashboard'),
    # Admin
    path('canteen-admin/dashboard/', views.admin_dashboard_view, name='admin_dashboard'),
    path('canteen-admin/users/', views.admin_users_view, name='admin_users'),
    path('canteen-admin/staff/', views.admin_staff_view, name='admin_staff'),
    path('canteen-admin/menu/', views.admin_menu_view, name='admin_menu'),
    path('canteen-admin/menu/<int:pk>/edit/', views.admin_menu_edit_view, name='admin_menu_edit'),
    path('canteen-admin/categories/', views.admin_categories_view, name='admin_categories'),
    path('canteen-admin/settings/', views.admin_settings_view, name='admin_settings'),
]
