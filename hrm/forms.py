from django import forms
from django.forms import ModelChoiceField
from organizations.models import branchslist, organizationlst
from .models import employeelst, employeesalary
import datetime


class OrgChoiceField(ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.org_name or str(obj.org_id)


class BranchChoiceField(ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.branch_name or str(obj.branch_id)


def get_org_queryset(user):
    """
    user অনুযায়ী organization queryset রিটার্ন করে —
    - superuser  -> সব active organization
    - org_id আছে -> শুধু নিজের organization
    - অন্যথায়    -> খালি queryset
    """
    if user is None:
        return organizationlst.objects.filter(is_active=True)

    if getattr(user, 'is_superuser', False):
        return organizationlst.objects.filter(is_active=True)
    elif getattr(user, 'org_id', None) is not None:
        return organizationlst.objects.filter(is_active=True, org_id=user.org_id)
    else:
        return organizationlst.objects.none()


class EmployeeForm(forms.ModelForm):
    org_id = OrgChoiceField(
        queryset=organizationlst.objects.filter(is_active=True),  # __init__ এ user অনুযায়ী override হবে
        required=True,
        empty_label=None,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'org_id'})
    )
    branch_id = BranchChoiceField(
        queryset=branchslist.objects.none(),
        required=True,
        empty_label=None,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'branch_id'})
    )

    class Meta:
        model = employeelst
        fields = [
            'emp_code', 'org_id', 'branch_id',
            'first_name', 'last_name', 'date_of_birth', 'gender',
            'blood_group', 'marital_status', 'nid_no', 'passport_no', 'photo',
            'personal_email', 'official_email', 'phone', 'emergency_phone',
            'present_address', 'permanent_address',
            'designation', 'department', 'joining_date', 'basic_salary', 'is_active',
        ]
        widgets = {
            'emp_code':          forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. EMP-001'}),
            'first_name':        forms.TextInput(attrs={'class': 'form-control'}),
            'last_name':         forms.TextInput(attrs={'class': 'form-control'}),
            'date_of_birth':     forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'gender':            forms.Select(attrs={'class': 'form-select'}),
            'blood_group':       forms.Select(attrs={'class': 'form-select'}),
            'marital_status':    forms.Select(attrs={'class': 'form-select'}),
            'nid_no':            forms.TextInput(attrs={'class': 'form-control'}),
            'passport_no':       forms.TextInput(attrs={'class': 'form-control'}),
            'photo':             forms.FileInput(attrs={'class': 'form-control'}),
            'personal_email':    forms.EmailInput(attrs={'class': 'form-control'}),
            'official_email':    forms.EmailInput(attrs={'class': 'form-control'}),
            'phone':             forms.TextInput(attrs={'class': 'form-control'}),
            'emergency_phone':   forms.TextInput(attrs={'class': 'form-control'}),
            'present_address':   forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'permanent_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'designation':       forms.TextInput(attrs={'class': 'form-control'}),
            'department':        forms.TextInput(attrs={'class': 'form-control'}),
            'joining_date':      forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'basic_salary':      forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': '0.00'}),
            'is_active':         forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.required = False

        required_fields = [
            'emp_code', 'org_id', 'branch_id', 'present_address', 'date_of_birth', 'gender', 'blood_group',
            'first_name', 'last_name', 'joining_date', 'phone', 'basic_salary', 'marital_status', 'nid_no'
        ]
        for field_name in required_fields:
            self.fields[field_name].required = True
            self.fields[field_name].widget.attrs['required'] = True

        self.fields['org_id'].queryset = get_org_queryset(self.user)
        self.fields['org_id'].empty_label = None

        if self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None and not self.is_bound \
                and not (self.instance and self.instance.pk):
            self.fields['org_id'].initial = self.user.org_id
            self.fields['org_id'].widget.attrs['disabled'] = True

        # ── Add form: the logged in user's Organization (superuser too; else the first one) and Branch selected,
        #    and the Branch list is that Organization's (it was empty for a superuser) ──
        is_add = not self.is_bound and not (self.instance and not self.instance._state.adding)
        if is_add and not self.fields['org_id'].initial:
            orgs = self.fields['org_id'].queryset
            uo = getattr(self.user, 'org_id', None) if self.user is not None else None
            if uo and orgs.filter(pk=uo).exists():
                self.fields['org_id'].initial = uo
            elif orgs.exists():
                self.fields['org_id'].initial = orgs.order_by('pk').values_list('pk', flat=True).first()

        org_id = self._get_org_id_for_branch_filter() or (self.fields['org_id'].initial if is_add else None)
        if org_id:
            self.fields['branch_id'].queryset = branchslist.objects.filter(
                is_active=True, org_id=org_id
            )
        elif self.instance and not self.instance._state.adding and self.instance.branch_id_id:
            self.fields['branch_id'].queryset = branchslist.objects.filter(
                pk=self.instance.branch_id_id, is_active=True
            )
        else:
            self.fields['branch_id'].queryset = branchslist.objects.none()
        self.fields['branch_id'].empty_label = None
        if is_add and org_id and self.user is not None and getattr(self.user, 'branch_id', None) \
                and self.fields['branch_id'].queryset.filter(pk=self.user.branch_id).exists():
            self.fields['branch_id'].initial = self.user.branch_id

    def _get_org_id_for_branch_filter(self):
        if self.is_bound and self.data.get('org_id'):
            try:
                return int(self.data.get('org_id'))
            except (ValueError, TypeError):
                return None
        if self.instance and not self.instance._state.adding and self.instance.org_id_id:
            return self.instance.org_id_id
        if self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None:
            return self.user.org_id
        return None

    def clean(self):
        cleaned_data = super().clean()

        if self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None \
                and not cleaned_data.get('org_id'):
            try:
                cleaned_data['org_id'] = organizationlst.objects.get(
                    pk=self.user.org_id, is_active=True
                )
                self.cleaned_data['org_id'] = cleaned_data['org_id']
            except organizationlst.DoesNotExist:
                pass

        org = cleaned_data.get('org_id')
        branch = cleaned_data.get('branch_id')

        if org and branch and branch.org_id_id != org.org_id:
            self.add_error('branch_id', 'Selected branch does not belong to the selected organisation.')

        return cleaned_data

    def clean_emp_code(self):
        emp_code = self.cleaned_data.get('emp_code')
        if emp_code:
            qs = employeelst.objects.filter(emp_code__iexact=emp_code)
            if self.instance and not self.instance._state.adding:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(f'"{emp_code}" already exists. Please use a different code.')
        return emp_code

    def clean_basic_salary(self):
        value = self.cleaned_data.get('basic_salary')
        if value is None or value == 0:
            raise forms.ValidationError('Basic salary cannot be 0. Please enter a valid amount.')
        return value


class EmployeeFilterForm(forms.Form):
    org_id = OrgChoiceField(
        queryset=organizationlst.objects.filter(is_active=True),
        required=False,
        empty_label="-- All Organisations --",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    branch_id = BranchChoiceField(
        queryset=branchslist.objects.filter(is_active=True),
        required=False,
        empty_label="-- All Branches --",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    search = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Search...'})
    )
    is_active = forms.ChoiceField(
        required=False,
        choices=[('', 'All'), ('True', 'Active'), ('False', 'Inactive')],
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        self.fields['org_id'].queryset = get_org_queryset(self.user)

        org_id = self.data.get('org_id') if self.is_bound else None
        if org_id:
            try:
                self.fields['branch_id'].queryset = branchslist.objects.filter(
                    is_active=True, org_id=int(org_id)
                )
            except (ValueError, TypeError):
                pass
        elif self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None:
            self.fields['branch_id'].queryset = branchslist.objects.filter(
                is_active=True, org_id=self.user.org_id
            )


class SalaryForm(forms.ModelForm):
    YEAR_CHOICES = [(y, y) for y in range(2015, datetime.date.today().year + 2)]

    salary_year = forms.ChoiceField(
        choices=YEAR_CHOICES,
        initial=datetime.date.today().year,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    loan_ref = forms.CharField(
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'sal_loan_ref'})
    )

    # Bank / Mobile Banking account the salary is paid from (Banks Setup); filled by the page for the pay mode
    pay_account = forms.CharField(required=False, label='Bank / Account')

    class Meta:
        model = employeesalary
        fields = [
            'org_id', 'branch_id', 'emp_id',
            'salary_year', 'salary_month', 'salary_type', 'payment_mode', 'payment_date',
            'basic_amount', 'house_rent', 'medical_allowance',
            'transport_allowance', 'other_allowance',
            'bonus',
            'income_tax', 'provident_fund',
            'loan_deduction',
            'other_deduction',
            'remarks',
        ]
        widgets = {
            'org_id':               forms.Select(attrs={'class': 'form-select', 'id': 'sal_org_id'}),
            'branch_id':            forms.Select(attrs={'class': 'form-select', 'id': 'sal_branch_id'}),
            'emp_id':               forms.Select(attrs={'class': 'form-select', 'id': 'sal_emp_id'}),
            'salary_month':         forms.Select(attrs={'class': 'form-select'}),
            'salary_type':          forms.Select(attrs={'class': 'form-select'}),
            'payment_mode':         forms.Select(attrs={'class': 'form-select'}),
            'payment_date':         forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'basic_amount':         forms.NumberInput(attrs={'class': 'form-control salary-field', 'step': '0.01', 'value': '0', 'id': 'id_basic_amount'}),
            'house_rent':           forms.NumberInput(attrs={'class': 'form-control salary-field', 'step': '0.01', 'value': '0'}),
            'medical_allowance':    forms.NumberInput(attrs={'class': 'form-control salary-field', 'step': '0.01', 'value': '0'}),
            'transport_allowance':  forms.NumberInput(attrs={'class': 'form-control salary-field', 'step': '0.01', 'value': '0'}),
            'other_allowance':      forms.NumberInput(attrs={'class': 'form-control salary-field', 'step': '0.01', 'value': '0'}),
            'bonus':                forms.NumberInput(attrs={'class': 'form-control bonus-field', 'step': '0.01', 'value': '0'}),
            'income_tax':           forms.NumberInput(attrs={'class': 'form-control deduction-field', 'step': '0.01', 'value': '0'}),
            'provident_fund':       forms.NumberInput(attrs={'class': 'form-control deduction-field', 'step': '0.01', 'value': '0'}),
            'loan_deduction':       forms.NumberInput(attrs={'class': 'form-control deduction-field loan-deduction-field', 'step': '0.01', 'value': '0'}),
            'other_deduction':      forms.NumberInput(attrs={'class': 'form-control deduction-field', 'step': '0.01', 'value': '0'}),
            'remarks':              forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        self.fields['org_id'] = OrgChoiceField(
            queryset=get_org_queryset(self.user),
            required=True,
            empty_label=None,
            widget=forms.Select(attrs={'class': 'form-select', 'id': 'sal_org_id'})
        )
        self.fields['branch_id'] = BranchChoiceField(
            queryset=branchslist.objects.none(),
            required=True,
            empty_label=None,
            widget=forms.Select(attrs={'class': 'form-select', 'id': 'sal_branch_id'})
        )

        for field in self.fields.values():
            field.required = False

        required_fields = {
            'org_id':        'Please select an Organisation.',
            'branch_id':     'Please select a Branch.',
            'emp_id':        'Please select an Employee.',
            'salary_month':  'Please select a Salary Month.',
            'salary_year':   'Please select a Salary Year.',
            'basic_amount':  'Basic Amount is required.',
            'payment_mode':  'Please select a Payment Mode.',
            'payment_date':  'Payment Date is required.',
        }
        for field_name, error_msg in required_fields.items():
            self.fields[field_name].required = True
            self.fields[field_name].widget.attrs['required'] = True
            self.fields[field_name].error_messages = {
                'required': error_msg,
            }

        if self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None and not self.is_bound \
                and not (self.instance and self.instance.pk):
            self.fields['org_id'].initial = self.user.org_id
            self.fields['org_id'].widget.attrs['disabled'] = True

        # ── org_id অনুযায়ী branch_id queryset dynamically সেট করা ──
        org_id = self._get_org_id_for_branch_filter()
        if org_id:
            self.fields['branch_id'].queryset = branchslist.objects.filter(
                is_active=True, org_id=org_id
            )
        elif self.instance and not self.instance._state.adding and self.instance.branch_id_id:
            self.fields['branch_id'].queryset = branchslist.objects.filter(
                pk=self.instance.branch_id_id, is_active=True
            )
        else:
            self.fields['branch_id'].queryset = branchslist.objects.none()

        # ── FIX: org_id + branch_id দুটো অনুযায়ী emp_id queryset dynamically
        #    সেট করা — আগে এটা সবসময় employeelst.objects.filter(is_active=True)
        #    থাকতো, মানে org select করার পরও Django server-render এ SOB
        #    active employee দেখাতো, যতক্ষণ না JS দিয়ে branch change event
        #    fire করে fetch করে replace করা হতো। ──
        branch_id = self._get_branch_id_for_emp_filter()

        emp_qs = employeelst.objects.filter(is_active=True)
        if org_id:
            emp_qs = emp_qs.filter(org_id=org_id)
        if branch_id:
            emp_qs = emp_qs.filter(branch_id=branch_id)

        if not org_id and not branch_id:
            # org/branch এখনো কিছুই নির্ধারিত না হলে (fresh superuser add-form,
            # org fallback আগেই set হয়ে যাওয়ার কথা তাই এটা সাধারণত ঘটবে না,
            # তবু safety হিসেবে) — খালি queryset রেখে placeholder-only দেখানো,
            # JS দিয়ে org/branch select হলে পপুলেট হবে।
            if self.instance and not self.instance._state.adding and self.instance.emp_id_id:
                emp_qs = employeelst.objects.filter(pk=self.instance.emp_id_id)
            else:
                emp_qs = employeelst.objects.none()
        elif self.instance and not self.instance._state.adding and self.instance.emp_id_id \
                and not emp_qs.filter(pk=self.instance.emp_id_id).exists():
            # edit mode-এ existing employee-টা যদি (কোনো কারণে, যেমন
            # inactive/branch পরিবর্তন) filtered queryset-এ না থাকে, তবু
            # সেটা dropdown-এ available রাখা — নাহলে ModelChoiceField ওই
            # value-কে invalid ধরে ভুলভাবে reject করবে।
            emp_qs = emp_qs | employeelst.objects.filter(pk=self.instance.emp_id_id)

        self.fields['emp_id'].queryset = emp_qs

    def _get_org_id_for_branch_filter(self):
        if self.is_bound and self.data.get('org_id'):
            try:
                return int(self.data.get('org_id'))
            except (ValueError, TypeError):
                return None
        if self.instance and not self.instance._state.adding and self.instance.org_id_id:
            return self.instance.org_id_id
        if self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None:
            return self.user.org_id
        return None

    def _get_branch_id_for_emp_filter(self):
        """FIX: org_id-এর মতোই branch_id-ও bound data / instance থেকে ধরে
        emp_id queryset filter করতে ব্যবহার করা হয়।"""
        if self.is_bound and self.data.get('branch_id'):
            try:
                return int(self.data.get('branch_id'))
            except (ValueError, TypeError):
                return None
        if self.instance and not self.instance._state.adding and self.instance.branch_id_id:
            return self.instance.branch_id_id
        return None

    def clean(self):
        cleaned_data = super().clean()

        if self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None \
                and not cleaned_data.get('org_id'):
            try:
                cleaned_data['org_id'] = organizationlst.objects.get(
                    pk=self.user.org_id, is_active=True
                )
                self.cleaned_data['org_id'] = cleaned_data['org_id']
            except organizationlst.DoesNotExist:
                pass

        org = cleaned_data.get('org_id')
        branch = cleaned_data.get('branch_id')

        if org and branch and branch.org_id_id != org.org_id:
            self.add_error('branch_id', 'Selected branch does not belong to the selected organisation.')

        # Bank / Mobile Banking account of the pay mode (accounts of the logged-in user's org / branch)
        mode = cleaned_data.get('payment_mode')
        cleaned_data['_bank'], cleaned_data['_mb'] = None, None
        if mode:
            from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
            acc_org, acc_branch = user_org_branch(self.user, getattr(org, 'pk', None), getattr(branch, 'pk', None))
            try:
                bank, mb, _label = resolve_pay_account(acc_org, acc_branch, mode, cleaned_data.get('pay_account'), required=True)
                cleaned_data['_bank'], cleaned_data['_mb'] = bank, mb
            except ValueError as e:
                self.add_error('pay_account', str(e))
        self.instance.bank_id = cleaned_data['_bank']
        self.instance.mb_account_id = cleaned_data['_mb']

        return cleaned_data

    def clean_basic_amount(self):
        value = self.cleaned_data.get('basic_amount')
        if value is None or value < 0:
            raise forms.ValidationError('Basic Amount cannot be negative.')
        return value

    def clean_loan_deduction(self):
        value = self.cleaned_data.get('loan_deduction')
        if value is not None and value < 0:
            raise forms.ValidationError('Loan Deduction cannot be negative.')
        return value

    def clean_salary_year(self):
        return int(self.cleaned_data.get('salary_year') or 0)


class SalaryFilterForm(forms.Form):
    YEAR_CHOICES = [('', 'All Years')] + [(y, y) for y in range(2015, datetime.date.today().year + 2)]
    MONTH_CHOICES_FILTER = [('', 'All Months')] + list(employeesalary._meta.get_field('salary_month').choices)

    org_id = OrgChoiceField(
        queryset=organizationlst.objects.filter(is_active=True),
        required=False,
        empty_label='All Organizations',
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    branch_id = BranchChoiceField(
        queryset=branchslist.objects.filter(is_active=True),
        required=False,
        empty_label='All Branches',
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    emp_id = forms.ModelChoiceField(
        queryset=employeelst.objects.filter(is_active=True),
        required=False,
        empty_label='All Employees',
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    salary_year = forms.ChoiceField(
        choices=YEAR_CHOICES, required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    salary_month = forms.ChoiceField(
        choices=MONTH_CHOICES_FILTER, required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        self.fields['org_id'].queryset = get_org_queryset(self.user)

        org_id = self.data.get('org_id') if self.is_bound else None
        if org_id:
            try:
                self.fields['branch_id'].queryset = branchslist.objects.filter(
                    is_active=True, org_id=int(org_id)
                )
            except (ValueError, TypeError):
                pass
        elif self.user is not None and not getattr(self.user, 'is_superuser', False) \
                and getattr(self.user, 'org_id', None) is not None:
            self.fields['branch_id'].queryset = branchslist.objects.filter(
                is_active=True, org_id=self.user.org_id
            )