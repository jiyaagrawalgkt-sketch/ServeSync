from django.contrib import admin
from .models import Inventory


@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    list_display = ('menu_item', 'quantity', 'availability_status', 'low_stock_threshold', 'updated_at')
    list_filter = ('availability_status',)
    search_fields = ('menu_item__name',)
