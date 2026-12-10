"""Forms for managing categories and menu items."""
from django import forms
from .models import Category, MenuItem


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. South Indian, Snacks, Beverages'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Short category description'}),
        }


class MenuItemForm(forms.ModelForm):
    initial_stock = forms.IntegerField(
        min_value=0,
        initial=25,
        required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        help_text='Initial stock quantity in inventory.',
    )

    class Meta:
        model = MenuItem
        fields = ['name', 'category', 'price', 'description', 'image', 'is_veg', 'prep_time_minutes', 'available']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Masala Dosa'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.50', 'min': '1'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Describe ingredients and serving size'}),
            'image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'is_veg': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'prep_time_minutes': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '60'}),
            'available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
