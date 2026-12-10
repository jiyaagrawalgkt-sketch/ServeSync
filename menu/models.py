"""Models for Food Categories and Menu Items."""
from decimal import Decimal
from django.core.validators import MinValueValidator
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    name = models.CharField(max_length=150, db_index=True)
    description = models.TextField()
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('1.00'))],
    )
    image = models.ImageField(upload_to='food/', blank=True, null=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='items',
    )
    available = models.BooleanField(default=True, db_index=True)
    is_veg = models.BooleanField(default=True)
    prep_time_minutes = models.PositiveIntegerField(default=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['category__name', 'name']

    def __str__(self):
        return f'{self.name} (₹{self.price})'

    @property
    def is_orderable(self):
        """Item is orderable only when both flag and inventory confirm stock > 0."""
        if not self.available:
            return False
        inv = getattr(self, 'inventory', None)
        if inv is None:
            return True
        return inv.availability_status and inv.quantity > 0

    @property
    def stock_quantity(self):
        inv = getattr(self, 'inventory', None)
        return inv.quantity if inv else 0
