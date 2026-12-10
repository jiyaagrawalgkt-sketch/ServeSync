"""Role-based access control decorators and DRF permissions."""
from functools import wraps
from django.contrib.auth.views import redirect_to_login
from django.http import JsonResponse
from django.shortcuts import render
from rest_framework.permissions import BasePermission


def role_required(*allowed_roles):
    """Restrict a Django view to authenticated users with one of `allowed_roles`."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if request.headers.get('Accept', '').startswith('application/json'):
                    return JsonResponse({'detail': 'Authentication required.'}, status=401)
                return redirect_to_login(request.get_full_path())

            user_role = 'admin' if request.user.is_superuser else request.user.role
            if user_role not in allowed_roles:
                if request.headers.get('Accept', '').startswith('application/json'):
                    return JsonResponse({'detail': 'Permission denied for your role.'}, status=403)
                return render(
                    request,
                    '403.html',
                    {
                        'required_roles': allowed_roles,
                        'dashboard_url': request.user.get_dashboard_url(),
                    },
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


student_required = role_required('student')
staff_required = role_required('staff', 'admin')
admin_required = role_required('admin')


class IsStudent(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == 'student'
        )


class IsKitchenStaff(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.role in ('staff', 'admin') or request.user.is_superuser)
        )


class IsCanteenAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.role == 'admin' or request.user.is_superuser)
        )
