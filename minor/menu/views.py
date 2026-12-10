"""Views and API endpoints for browsing menu items and categories."""
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated

from accounts.permissions import IsCanteenAdmin, student_required
from .models import Category, MenuItem
from .serializers import CategorySerializer, MenuItemSerializer


@student_required
def student_menu_view(request):
    """Student food menu with search, category filter, and availability filter."""
    categories = Category.objects.all()
    items = MenuItem.objects.select_related('category', 'inventory').all()

    search_query = request.GET.get('q', '').strip()
    category_id = request.GET.get('category', '').strip()
    availability = request.GET.get('availability', 'all').strip()

    if search_query:
        items = items.filter(
            Q(name__icontains=search_query) | Q(description__icontains=search_query)
        )
    if category_id.isdigit():
        items = items.filter(category_id=int(category_id))
    if availability == 'available':
        items = items.filter(available=True, inventory__quantity__gt=0)
    elif availability == 'unavailable':
        items = items.filter(Q(available=False) | Q(inventory__quantity=0))

    return render(
        request,
        'student/menu.html',
        {
            'categories': categories,
            'items': items,
            'search_query': search_query,
            'selected_category': category_id,
            'selected_availability': availability,
        },
    )


@student_required
def student_item_detail_view(request, pk):
    """Detailed view for a single food item with related items."""
    item = get_object_or_404(
        MenuItem.objects.select_related('category', 'inventory'),
        pk=pk,
    )
    related_items = (
        MenuItem.objects.select_related('category', 'inventory')
        .filter(category=item.category, available=True)
        .exclude(pk=item.pk)[:4]
    )
    return render(
        request,
        'student/item_detail.html',
        {
            'item': item,
            'related_items': related_items,
        },
    )


class CategoryListCreateAPIView(generics.ListCreateAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [AllowAny()]
        return [IsCanteenAdmin()]


class MenuItemListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = MenuItemSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated()]
        return [IsCanteenAdmin()]

    def get_queryset(self):
        qs = MenuItem.objects.select_related('category', 'inventory').all()
        search = self.request.query_params.get('search', '').strip()
        category = self.request.query_params.get('category', '').strip()
        available = self.request.query_params.get('available', '').strip().lower()

        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(description__icontains=search))
        if category.isdigit():
            qs = qs.filter(category_id=int(category))
        if available == 'true':
            qs = qs.filter(available=True, inventory__quantity__gt=0)
        elif available == 'false':
            qs = qs.filter(Q(available=False) | Q(inventory__quantity=0))
        return qs


class MenuItemDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = MenuItem.objects.select_related('category', 'inventory').all()
    serializer_class = MenuItemSerializer

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated()]
        return [IsCanteenAdmin()]
