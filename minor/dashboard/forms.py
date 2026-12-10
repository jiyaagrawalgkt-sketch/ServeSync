"""Forms for pickup slot and canteen settings management."""
from django import forms
from orders.models import PickupSlot


class PickupSlotForm(forms.ModelForm):
    class Meta:
        model = PickupSlot
        fields = ['start_time', 'end_time', 'capacity', 'is_active']
        widgets = {
            'start_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'capacity': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '500'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_time')
        end = cleaned.get('end_time')
        if start and end and end <= start:
            raise forms.ValidationError('End time must be after start time.')
        return cleaned
