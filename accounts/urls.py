from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.landing_view, name='landing'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('redirect-dashboard/', views.redirect_dashboard_view, name='redirect_dashboard'),
    path('student/profile/', views.student_profile_view, name='student_profile'),
    # API endpoints
    path('api/auth/me/', views.CurrentUserAPIView.as_view(), name='api_me'),
    path('api/admin/users/', views.UserManagementAPIView.as_view(), name='api_users'),
    path('api/admin/users/<int:pk>/toggle/', views.ToggleUserActiveAPIView.as_view(), name='api_user_toggle'),
]
