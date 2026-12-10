"""Signals to ensure every MenuItem has an Inventory record."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from menu.models import MenuItem
from .models import Inventory


@receiver(post_save, sender=MenuItem)
def ensure_inventory_exists(sender, instance, created, **kwargs):
    if created:
        Inventory.objects.get_or_create(
            menu_item=instance,
            defaults={
                'quantity': 25 if instance.available else 0,
                'availability_status': instance.available,
            },
        )
