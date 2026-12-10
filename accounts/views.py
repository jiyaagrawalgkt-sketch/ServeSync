"""Views and API endpoints for authentication, profiles, and user administration."""
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from menu.models import Category, MenuItem
from orders.models import PickupSlot
from orders.services import get_queue_prediction

from .forms import LoginForm, StudentProfileForm, StudentRegistrationForm
from .models import User
from .permissions import IsCanteenAdmin, student_required
from .serializers import UserAdminSerializer, UserSerializer


def landing_view(request):
    """Public landing page showcasing LNCT Smart Canteen and live menu highlights."""
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url())

    categories = Category.objects.all()[:6]
    featured_items = MenuItem.objects.select_related('category', 'inventory').filter(available=True)[:6]
    active_slots = PickupSlot.objects.filter(is_active=True)[:4]
    queue_prediction = get_queue_prediction()
    return render(
        request,
        'public/landing.html',
        {
            'categories': categories,
            'featured_items': featured_items,
            'active_slots': active_slots,
            'queue_prediction': queue_prediction,
        },
    )


def login_view(request):
    """Unified login view with role-based redirection."""
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url())

    next_url = request.GET.get('next') or request.POST.get('next') or ''
    if request.method == 'POST':
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f'Welcome back, {user.name}!')
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect(user.get_dashboard_url())
    else:
        form = LoginForm(request=request)

    return render(request, 'public/login.html', {'form': form, 'next': next_url})


def register_view(request):
    """Student self-registration page."""
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url())

    if request.method == 'POST':
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Account created successfully! Welcome to LNCT Smart Canteen.')
            return redirect(user.get_dashboard_url())
    else:
        form = StudentRegistrationForm()

    return render(request, 'public/register.html', {'form': form})


@login_required
def logout_view(request):
    """Secure logout (clears session and redirects to landing)."""
    if request.method == 'POST':
        logout(request)
        messages.info(request, 'You have been signed out securely.')
        return redirect('accounts:landing')
    logout(request)
    messages.info(request, 'You have been signed out securely.')
    return redirect('accounts:landing')


@login_required
def redirect_dashboard_view(request):
    """Redirect authenticated user to their role-specific dashboard."""
    return redirect(request.user.get_dashboard_url())


@student_required
def student_profile_view(request):
    """Student profile management & password change."""
    profile_form = StudentProfileForm(instance=request.user)
    password_form = PasswordChangeForm(user=request.user)

    for field in password_form.fields.values():
        field.widget.attrs['class'] = 'form-control'

    if request.method == 'POST':
        action = request.POST.get('action', 'profile')
        if action == 'profile':
            profile_form = StudentProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Profile updated successfully.')
                return redirect('accounts:student_profile')
        elif action == 'password':
            password_form = PasswordChangeForm(user=request.user, data=request.POST)
            for field in password_form.fields.values():
                field.widget.attrs['class'] = 'form-control'
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully.')
                return redirect('accounts:student_profile')

    return render(
        request,
        'student/profile.html',
        {
            'profile_form': profile_form,
            'password_form': password_form,
        },
    )


class CurrentUserAPIView(APIView):
    """GET/PATCH current authenticated user profile."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class UserManagementAPIView(generics.ListAPIView):
    """Admin-only list of users, filterable by role."""

    permission_classes = [IsCanteenAdmin]
    serializer_class = UserAdminSerializer

    def get_queryset(self):
        qs = User.objects.all().order_by('-created_at')
        role = self.request.query_params.get('role')
        if role in ('student', 'staff', 'admin'):
            qs = qs.filter(role=role)
        return qs


class ToggleUserActiveAPIView(APIView):
    """Admin-only endpoint to activate/deactivate a user account."""

    permission_classes = [IsCanteenAdmin]

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        if user.pk == request.user.pk:
            return Response(
                {'detail': 'You cannot deactivate your own account.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_active = not user.is_active
        user.save(update_fields=['is_active'])
        return Response({'id': user.id, 'is_active': user.is_active})
