"""Models for Pickup Slots, Orders, Order Items, and Order Status History."""
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from menu.models import MenuItem


class PickupSlot(models.Model):
    start_time = models.TimeField()
    end_time = models.TimeField()
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    booked_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['start_time']
        constraints = [
            models.CheckConstraint(
                condition=Q(booked_count__lte=F('capacity')),
                name='pickup_slot_booked_lte_capacity',
            ),
        ]

    def __str__(self):
        return f'{self.label} ({self.remaining_capacity}/{self.capacity} left)'

    @property
    def label(self):
        return f"{self.start_time.strftime('%I:%M %p')} - {self.end_time.strftime('%I:%M %p')}"

    @property
    def remaining_capacity(self):
        return max(0, self.capacity - self.booked_count)

    @property
    def is_available(self):
        return self.is_active and self.booked_count < self.capacity


class Order(models.Model):
    class Status(models.TextChoices):
        PLACED = 'Placed', 'Placed'
        ACCEPTED = 'Accepted', 'Accepted'
        PREPARING = 'Preparing', 'Preparing'
        READY = 'Ready', 'Ready'
        COMPLETED = 'Completed', 'Completed'
        CANCELLED = 'Cancelled', 'Cancelled'

    ALLOWED_TRANSITIONS = {
        Status.PLACED: [Status.ACCEPTED, Status.CANCELLED],
        Status.ACCEPTED: [Status.PREPARING, Status.CANCELLED],
        Status.PREPARING: [Status.READY, Status.CANCELLED],
        Status.READY: [Status.COMPLETED],
        Status.COMPLETED: [],
        Status.CANCELLED: [],
    }

    STATUS_BADGE_MAP = {
        Status.PLACED: 'primary',
        Status.ACCEPTED: 'info',
        Status.PREPARING: 'warning',
        Status.READY: 'success',
        Status.COMPLETED: 'secondary',
        Status.CANCELLED: 'danger',
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='orders',
    )
    unique_token = models.CharField(max_length=24, unique=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PLACED,
        db_index=True,
    )
    pickup_slot = models.ForeignKey(
        PickupSlot,
        on_delete=models.PROTECT,
        related_name='orders',
    )
    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    notes = models.TextField(blank=True)
    idempotency_key = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.unique_token} - {self.user.name} ({self.status})'

    @property
    def badge_class(self):
        return self.STATUS_BADGE_MAP.get(self.status, 'secondary')

    @property
    def next_staff_status(self):
        progression = {
            self.Status.PLACED: self.Status.ACCEPTED,
            self.Status.ACCEPTED: self.Status.PREPARING,
            self.Status.PREPARING: self.Status.READY,
            self.Status.READY: self.Status.COMPLETED,
        }
        return progression.get(self.status)

    @property
    def progress_step(self):
        steps = {
            self.Status.PLACED: 1,
            self.Status.ACCEPTED: 2,
            self.Status.PREPARING: 3,
            self.Status.READY: 4,
            self.Status.COMPLETED: 5,
            self.Status.CANCELLED: 0,
        }
        return steps.get(self.status, 0)

    def can_transition_to(self, new_status):
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, [])


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
    )
    menu_item = models.ForeignKey(
        MenuItem,
        on_delete=models.PROTECT,
        related_name='order_items',
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    price_at_purchase = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.quantity}x {self.menu_item.name} @ ₹{self.price_at_purchase}'

    @property
    def subtotal(self):
        return self.price_at_purchase * self.quantity


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    previous_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='status_changes',
    )
    note = models.CharField(max_length=255, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']
        verbose_name_plural = 'Order Status Histories'

    def __str__(self):
        return f'{self.order.unique_token}: {self.previous_status or "NEW"} -> {self.new_status}'
