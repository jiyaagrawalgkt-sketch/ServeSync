"""Custom User model and role-based manager for LNCT Smart Canteen."""
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    """Manager for email-authenticated User model."""

    def create_user(self, email, name, password=None, role='student', **extra_fields):
        if not email:
            raise ValueError('Users must provide a valid email address.')
        if not name:
            raise ValueError('Users must provide a full name.')

        email = self.normalize_email(email).lower()
        user = self.model(email=email, name=name.strip(), role=role, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(
            email=email,
            name=name,
            password=password,
            role=User.Role.ADMIN,
            **extra_fields,
        )


class User(AbstractBaseUser, PermissionsMixin):
    """Unified User model supporting Student, Kitchen Staff, and Admin roles."""

    class Role(models.TextChoices):
        STUDENT = 'student', 'Student'
        STAFF = 'staff', 'Kitchen Staff'
        ADMIN = 'admin', 'Admin'

    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True, db_index=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )
    enrollment_number = models.CharField(max_length=50, blank=True)
    department = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        return f'{self.name} ({self.get_role_display()})'

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_kitchen_staff(self):
        return self.role == self.Role.STAFF

    @property
    def is_canteen_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    def get_dashboard_url(self):
        if self.is_canteen_admin:
            return '/canteen-admin/dashboard/'
        if self.is_kitchen_staff:
            return '/kitchen/dashboard/'
        return '/student/dashboard/'
