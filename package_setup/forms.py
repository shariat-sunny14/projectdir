from django import forms
from .models import package_list


class PackageForm(forms.ModelForm):
    class Meta:
        model = package_list
        fields = [
            'package_no', 'package_name', 'package_code', 'package_description',
            'package_img',
            'is_board', 'is_pharmacy', 'is_grocery', 'is_sanitary',
            'installation_fee', 'installation_discount', 'installation_discount_percentage',
            'service_fee', 'service_discount', 'service_discount_percentage',
            'is_active',
        ]
        widgets = {
            'package_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Package No'}),
            'package_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Package Name'}),
            'package_code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Package Code'}),
            'package_description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Description'}),
            'package_img': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),

            'installation_fee': forms.NumberInput(attrs={'class': 'form-control fee-input', 'step': '0.01', 'placeholder': '0.00', 'id': 'id_installation_fee'}),
            'installation_discount': forms.NumberInput(attrs={'class': 'form-control discount-amount', 'step': '0.01', 'placeholder': '0.00', 'id': 'id_installation_discount', 'data-fee': 'id_installation_fee', 'data-percentage': 'id_installation_discount_percentage'}),
            'installation_discount_percentage': forms.NumberInput(attrs={'class': 'form-control discount-percentage', 'step': '0.01', 'placeholder': '0.00', 'id': 'id_installation_discount_percentage', 'data-fee': 'id_installation_fee', 'data-amount': 'id_installation_discount'}),

            'service_fee': forms.NumberInput(attrs={'class': 'form-control fee-input', 'step': '0.01', 'placeholder': '0.00', 'id': 'id_service_fee'}),
            'service_discount': forms.NumberInput(attrs={'class': 'form-control discount-amount', 'step': '0.01', 'placeholder': '0.00', 'id': 'id_service_discount', 'data-fee': 'id_service_fee', 'data-percentage': 'id_service_discount_percentage'}),
            'service_discount_percentage': forms.NumberInput(attrs={'class': 'form-control discount-percentage', 'step': '0.01', 'placeholder': '0.00', 'id': 'id_service_discount_percentage', 'data-fee': 'id_service_fee', 'data-amount': 'id_service_discount'}),

            'is_board': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_pharmacy': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_grocery': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_sanitary': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }