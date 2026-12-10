"""Inventory model tracking stock quantities and item availability."""
from django.db import models
from menu.models import MenuItem


class Inventory(models.Model):
    menu_item = models.OneToOneField(
        MenuItem,
        on_delete=models.CASCADE,
        related_name='inventory',
    )
    quantity = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=10)
    availability_status = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['menu_item__name']
        verbose_name_plural = 'Inventories'

    def __str__(self):
        return f'{self.menu_item.name}: {self.quantity} units'

    @property
    def is_low_stock(self):
        return 0 < self.quantity <= self.low_stock_threshold

    def save(self, *args, **kwargs):
        if self.quantity == 0:
            self.availability_status = False
        super().save(*args, **kwargs)
        effective_available = bool(self.availability_status and self.quantity > 0)
        MenuItem.objects.filter(pk=self.menu_item_id).update(available=effective_available)
