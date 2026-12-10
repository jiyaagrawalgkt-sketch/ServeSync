"""DRF serializers for categories and menu items."""
from rest_framework import serializers
from .models import Category, MenuItem


class CategorySerializer(serializers.ModelSerializer):
    item_count = serializers.IntegerField(source='items.count', read_only=True)

    class Meta:
        model = Category
        fields = ['id', 'name', 'description', 'item_count']


class MenuItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    stock_quantity = serializers.SerializerMethodField()
    is_orderable = serializers.BooleanField(read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = MenuItem
        fields = [
            'id',
            'name',
            'description',
            'price',
            'image',
            'image_url',
            'category',
            'category_name',
            'available',
            'is_veg',
            'prep_time_minutes',
            'stock_quantity',
            'is_orderable',
            'created_at',
        ]
        read_only_fields = ['id', 'created_at']

    def get_stock_quantity(self, obj):
        inv = getattr(obj, 'inventory', None)
        return inv.quantity if inv else 0

    def get_image_url(self, obj):
        if obj.image:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.image.url)
            return obj.image.url
        return ''
