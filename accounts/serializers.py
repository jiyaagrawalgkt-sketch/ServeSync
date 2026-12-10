"""DRF serializers for accounts."""
from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = User
        fields = [
            'id',
            'name',
            'email',
            'role',
            'role_display',
            'enrollment_number',
            'department',
            'phone',
            'is_active',
            'created_at',
        ]
        read_only_fields = ['id', 'email', 'role', 'is_active', 'created_at']


class UserAdminSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = User
        fields = [
            'id',
            'name',
            'email',
            'role',
            'role_display',
            'enrollment_number',
            'department',
            'phone',
            'is_active',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']
