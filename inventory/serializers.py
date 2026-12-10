"""DRF serializers for inventory."""
from rest_framework import serializers
from .models import Inventory


class InventorySerializer(serializers.ModelSerializer):
    menu_item_name = serializers.CharField(source='menu_item.name', read_only=True)
    category_name = serializers.CharField(source='menu_item.category.name', read_only=True)
    price = serializers.DecimalField(source='menu_item.price', max_digits=8, decimal_places=2, read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = Inventory
        fields = [
            'id',
            'menu_item',
            'menu_item_name',
            'category_name',
            'price',
            'quantity',
            'low_stock_threshold',
            'availability_status',
            'is_low_stock',
            'updated_at',
        ]
        read_only_fields = ['id', 'menu_item', 'updated_at']
