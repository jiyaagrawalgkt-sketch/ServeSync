"""Views and API endpoints for inventory management (Kitchen Staff & Admin)."""
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsKitchenStaff, admin_required, staff_required
from .models import Inventory
from .serializers import InventorySerializer


def _handle_inventory_post(request, redirect_name):
    """Shared handler for updating inventory stock/availability from staff or admin pages."""
    inv_id = request.POST.get('inventory_id')
    inv = get_object_or_404(Inventory.objects.select_related('menu_item'), pk=inv_id)

    try:
        quantity = int(request.POST.get('quantity', inv.quantity))
        if quantity < 0:
            raise ValueError('Quantity cannot be negative.')
    except (TypeError, ValueError):
        messages.error(request, 'Please provide a valid non-negative stock quantity.')
        return redirect(redirect_name)

    availability_status = request.POST.get('availability_status') == 'on'
    if quantity > 0 and 'mark_available' in request.POST:
        availability_status = True
    elif quantity == 0:
        availability_status = False

    inv.quantity = quantity
    inv.availability_status = availability_status
    inv.save()
    messages.success(
        request,
        f'Updated {inv.menu_item.name}: {inv.quantity} units ({ "Available" if inv.availability_status else "Unavailable" }).',
    )
    return redirect(redirect_name)


@staff_required
def kitchen_inventory_view(request):
    """Kitchen staff inventory management page."""
    if request.method == 'POST':
        return _handle_inventory_post(request, 'inventory:kitchen_inventory')

    q = request.GET.get('q', '').strip()
    filter_state = request.GET.get('state', 'all')
    items = Inventory.objects.select_related('menu_item', 'menu_item__category').all()
    if q:
        items = items.filter(Q(menu_item__name__icontains=q) | Q(menu_item__category__name__icontains=q))
    if filter_state == 'low':
        items = items.filter(quantity__gt=0, quantity__lte=10)
    elif filter_state == 'out':
        items = items.filter(Q(quantity=0) | Q(availability_status=False))
    elif filter_state == 'available':
        items = items.filter(availability_status=True, quantity__gt=0)

    return render(
        request,
        'kitchen/inventory.html',
        {
            'inventories': items,
            'search_query': q,
            'filter_state': filter_state,
        },
    )


@admin_required
def admin_inventory_view(request):
    """Admin inventory management page."""
    if request.method == 'POST':
        return _handle_inventory_post(request, 'inventory:admin_inventory')

    q = request.GET.get('q', '').strip()
    items = Inventory.objects.select_related('menu_item', 'menu_item__category').all()
    if q:
        items = items.filter(Q(menu_item__name__icontains=q) | Q(menu_item__category__name__icontains=q))

    return render(
        request,
        'admin/inventory.html',
        {
            'inventories': items,
            'search_query': q,
        },
    )


class InventoryListAPIView(generics.ListAPIView):
    permission_classes = [IsKitchenStaff]
    serializer_class = InventorySerializer
    queryset = Inventory.objects.select_related('menu_item', 'menu_item__category').all()


class InventoryUpdateAPIView(APIView):
    permission_classes = [IsKitchenStaff]

    def patch(self, request, pk):
        inv = get_object_or_404(Inventory.objects.select_related('menu_item'), pk=pk)
        quantity = request.data.get('quantity', inv.quantity)
        try:
            quantity = int(quantity)
            if quantity < 0:
                raise ValueError
        except (TypeError, ValueError):
            return Response({'detail': 'Invalid non-negative quantity required.'}, status=status.HTTP_400_BAD_REQUEST)

        availability = request.data.get('availability_status', inv.availability_status)
        if isinstance(availability, str):
            availability = availability.lower() in ('true', '1', 'yes', 'on')

        inv.quantity = quantity
        inv.availability_status = bool(availability) and quantity > 0
        inv.save()
        return Response(InventorySerializer(inv).data)
