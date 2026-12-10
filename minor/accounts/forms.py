"""Forms for authentication, profile updates, and staff management."""
from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password

from .models import User


class LoginForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(
            attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'you@lnct.ac.in',
                'autocomplete': 'email',
            }
        )
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control form-control-lg',
                'placeholder': 'Enter your password',
                'autocomplete': 'current-password',
            }
        )
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email', '').strip().lower()
        password = cleaned_data.get('password')

        if email and password:
            self.user_cache = authenticate(self.request, username=email, password=password)
            if self.user_cache is None:
                raise forms.ValidationError('Invalid email or password. Please try again.')
            if not self.user_cache.is_active:
                raise forms.ValidationError('This account has been deactivated. Contact canteen admin.')
        return cleaned_data

    def get_user(self):
        return self.user_cache


class StudentRegistrationForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Minimum 6 characters'}
        )
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Re-enter password'}
        )
    )

    class Meta:
        model = User
        fields = ['name', 'email', 'enrollment_number', 'department', 'phone']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Aarav Sharma'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'student@lnct.ac.in'}),
            'enrollment_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '0103CS231001'}),
            'department': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CSE / IT / ECE / ME'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 9876543210'}),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password')
        validate_password(password)
        return password

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get('password')
        p2 = cleaned_data.get('confirm_password')
        if p1 and p2 and p1 != p2:
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned_data

    def save(self, commit=True):
        # Role is strictly forced to student on public self-registration
        user = User.objects.create_user(
            email=self.cleaned_data['email'],
            name=self.cleaned_data['name'],
            password=self.cleaned_data['password'],
            role=User.Role.STUDENT,
            enrollment_number=self.cleaned_data.get('enrollment_number', ''),
            department=self.cleaned_data.get('department', ''),
            phone=self.cleaned_data.get('phone', ''),
        )
        return user


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['name', 'enrollment_number', 'department', 'phone']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'enrollment_number': forms.TextInput(attrs={'class': 'form-control'}),
            'department': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
        }


class StaffCreateForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Initial password'})
    )
    role = forms.ChoiceField(
        choices=[
            (User.Role.STAFF, 'Kitchen Staff'),
            (User.Role.ADMIN, 'Admin'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = User
        fields = ['name', 'email', 'role', 'phone']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Staff full name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'staff@lnct.ac.in'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 9876543210'}),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('A user with this email already exists.')
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password')
        validate_password(password)
        return password

    def save(self, commit=True):
        role = self.cleaned_data['role']
        return User.objects.create_user(
            email=self.cleaned_data['email'],
            name=self.cleaned_data['name'],
            password=self.cleaned_data['password'],
            role=role,
            phone=self.cleaned_data.get('phone', ''),
            is_staff=(role == User.Role.ADMIN),
        )
