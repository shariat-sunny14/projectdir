from django import forms

from module_setup.models import feature_list, module_list, module_type
from .models import feature_documentation


# ---------------------------------------------------------------------------
# Custom ModelChoiceFields: dropdown-e value hisebe pk (module_id/type_id/
# feature_id) e jabe, kintu UI-te label hisebe *_name dekhabe. Ei fix
# models.py-r __str__() na chhuye shudhu ei form-er dropdown-e kaj korbe.
# ---------------------------------------------------------------------------
class ModuleChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.module_name or f"Module {obj.module_id}"


class TypeChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.type_name or f"Type {obj.type_id}"


class FeatureChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.feature_name or f"Feature {obj.feature_id}"


class FeatureDocumentationForm(forms.ModelForm):
    # ------------------------------------------------------------------
    # BUG FIX #1: the previous version filtered `is_active=True` on the
    # Module queryset. Since module_list.is_active defaults to False and
    # most existing rows were never explicitly activated, this silently
    # produced an EMPTY dropdown (no names showing at all). Show every
    # module here; use the checkbox in module_setup to control listing
    # elsewhere in the ERP, not this documentation form.
    #
    # BUG FIX #2: Type/Feature querysets were left at their Django
    # default (ALL rows, unfiltered) on a fresh "Add" form, so before a
    # Module was even picked, both dropdowns already listed every type
    # and every feature in the system - defeating the point of the
    # cascade. They start empty here and get populated only once a
    # parent is selected (via AJAX) or when editing an existing record
    # (handled in __init__ below).
    #
    # BUG FIX #3: module_id/type_id/feature_id UI-te ID dekhachhilo,
    # name na - karon Django default ModelChoiceField label banate
    # str(obj) call kore, ar model-er __str__() e bug ache
    # (`str(self.module_id) or self.module_name` - first operand shobshomoy
    # truthy, tai `or` er porer part kokhono trigger hoy na). Ei fix
    # __str__() na chhuye custom label_from_instance() diye label banaye.
    # ------------------------------------------------------------------
    module_id = ModuleChoiceField(
        queryset=module_list.objects.all().order_by('module_name'),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select premium-select', 'id': 'id_module_id'})
    )
    type_id = TypeChoiceField(
        queryset=module_type.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select premium-select', 'id': 'id_type_id'})
    )
    feature_id = FeatureChoiceField(
        queryset=feature_list.objects.none(),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select premium-select', 'id': 'id_feature_id'})
    )

    class Meta:
        model = feature_documentation
        fields = [
            'module_id', 'type_id', 'feature_id',
            'title', 'description', 'purpose', 'who_can_use',
            'navigation', 'steps', 'required_fields', 'validation_rules',
            'permissions', 'common_mistakes', 'troubleshooting', 'tips',
            'faq', 'important_notes', 'screenshot', 'video_link', 'is_active',
        ]
        widgets = {
            # module_id, type_id, feature_id: ei tinta upore field-level e
            # already define kora hoyeche (custom ChoiceField hisebe), tai
            # ekhane repeat kora hoyni - Meta.widgets e thakle duplicate/
            # conflict hote pare.
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Patient Registration'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'purpose': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'who_can_use': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Reception, Doctor, Admin, Cashier, Lab User'}),

            'navigation': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 2,
                'placeholder': 'Main Menu > Patient Management > Patient Registration'}),
            'steps': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 6,
                'placeholder': 'Step 1: Open Patient Registration\nStep 2: Click "New Patient"\nStep 3: Enter details\nStep 4: Click Save'}),
            'required_fields': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 3,
                'placeholder': 'Patient Name\nMobile Number\nGender\nDate of Birth'}),
            'validation_rules': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'permissions': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 3,
                'placeholder': 'Create: Reception, Admin\nUpdate: Admin\nDelete: Admin\nApprove: Admin'}),
            'common_mistakes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'troubleshooting': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'tips': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'faq': forms.Textarea(attrs={
                'class': 'form-control', 'rows': 4,
                'placeholder': 'Q: Can I edit after saving?\nA: Yes, use the Edit button.'}),
            'important_notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),

            'screenshot': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'video_link': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://...'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # module_id field-e queryset already field declaration-e set kora
        # ache (module_list.objects.all().order_by('module_name')), tai
        # ekhane আলাদা kore set korar dorkar nei.

        # --- Type dropdown: module select-er upor depend kore ---
        if 'module_id' in self.data:
            try:
                module_pk = int(self.data.get('module_id'))
                self.fields['type_id'].queryset = module_type.objects.filter(
                    module_id=module_pk).order_by('type_name')
            except (ValueError, TypeError):
                self.fields['type_id'].queryset = module_type.objects.none()
        elif self.instance.pk and self.instance.module_id_id:
            self.fields['type_id'].queryset = module_type.objects.filter(
                module_id=self.instance.module_id_id).order_by('type_name')
        else:
            self.fields['type_id'].queryset = module_type.objects.none()

        # --- Feature dropdown: type select-er upor depend kore ---
        if 'type_id' in self.data:
            try:
                type_pk = int(self.data.get('type_id'))
                self.fields['feature_id'].queryset = feature_list.objects.filter(
                    type_id=type_pk).order_by('feature_name')
            except (ValueError, TypeError):
                self.fields['feature_id'].queryset = feature_list.objects.none()
        elif self.instance.pk and self.instance.type_id_id:
            self.fields['feature_id'].queryset = feature_list.objects.filter(
                type_id=self.instance.type_id_id).order_by('feature_name')
        else:
            self.fields['feature_id'].queryset = feature_list.objects.none()