"""DRF serializers for orders, order items, pickup slots, and status history."""
from rest_framework import serializers
from .models import Order, OrderItem, OrderStatusHistory, PickupSlot
from .services import get_queue_prediction


class PickupSlotSerializer(serializers.ModelSerializer):
    label = serializers.CharField(read_only=True)
    remaining_capacity = serializers.IntegerField(read_only=True)
    is_available = serializers.BooleanField(read_only=True)

    class Meta:
        model = PickupSlot
        fields = [
            'id',
            'start_time',
            'end_time',
            'label',
            'capacity',
            'booked_count',
            'remaining_capacity',
            'is_active',
            'is_available',
        ]


class OrderItemSerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source='menu_item.name', read_only=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = ['id', 'menu_item', 'menu_item_name', 'quantity', 'price_at_purchase', 'subtotal']


class OrderStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source='changed_by.name', read_only=True, default='System')

    class Meta:
        model = OrderStatusHistory
        fields = ['id', 'previous_status', 'new_status', 'changed_by_name', 'note', 'timestamp']


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    status_history = OrderStatusHistorySerializer(many=True, read_only=True)
    student_name = serializers.CharField(source='user.name', read_only=True)
    student_email = serializers.CharField(source='user.email', read_only=True)
    student_enrollment = serializers.CharField(source='user.enrollment_number', read_only=True)
    pickup_slot_label = serializers.CharField(source='pickup_slot.label', read_only=True)
    progress_step = serializers.IntegerField(read_only=True)
    badge_class = serializers.CharField(read_only=True)
    next_staff_status = serializers.CharField(read_only=True)
    queue_prediction = serializers.SerializerMethodField()

    def get_queue_prediction(self, obj):
        return get_queue_prediction(order=obj)

    class Meta:
        model = Order
        fields = [
            'id',
            'unique_token',
            'status',
            'badge_class',
            'progress_step',
            'next_staff_status',
            'queue_prediction',
            'student_name',
            'student_email',
            'student_enrollment',
            'pickup_slot',
            'pickup_slot_label',
            'total_amount',
            'notes',
            'items',
            'status_history',
            'created_at',
            'updated_at',
        ]
