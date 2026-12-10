from django.contrib import admin
from .models import Order, OrderItem, OrderStatusHistory, PickupSlot


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('price_at_purchase',)


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    readonly_fields = ('previous_status', 'new_status', 'changed_by', 'timestamp')


@admin.register(PickupSlot)
class PickupSlotAdmin(admin.ModelAdmin):
    list_display = ('start_time', 'end_time', 'capacity', 'booked_count', 'is_active')
    list_filter = ('is_active',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('unique_token', 'user', 'status', 'pickup_slot', 'total_amount', 'created_at')
    list_filter = ('status', 'pickup_slot')
    search_fields = ('unique_token', 'user__name', 'user__email')
    inlines = [OrderItemInline, OrderStatusHistoryInline]
