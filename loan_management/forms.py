from django import forms
from django.db.models import Sum

from organizations.models import organizationlst, branchslist
from hrm.models import employeelst
from hrm.forms import get_org_queryset  # ── আগে hrm.forms এ define করা হয়েছিল, reuse করা হচ্ছে ──
from .models import LoanTransaction, LoanType


# ==========================================================
# Base form — org_id, branch_id, employee সবগুলো ফর্মেই কমন
# ==========================================================
class BaseLoanForm(forms.ModelForm):
    org_id = forms.ModelChoiceField(
        queryset=organizationlst.objects.filter(is_active=True),  # __init__ এ user অনুযায়ী override হবে
        required=True,
        label="Organization",
        error_messages={"required": "Organization নির্বাচন করুন।"},
    )
    branch_id = forms.ModelChoiceField(
        queryset=branchslist.objects.none(),  # org select না হওয়া পর্যন্ত ফাঁকা
        required=True,
        label="Branch",
        error_messages={"required": "Branch নির্বাচন করুন।"},
    )
    employee = forms.ModelChoiceField(
        queryset=employeelst.objects.filter(is_active=True),
        required=True,
        label="Employee",
        error_messages={"required": "Employee নির্বাচন করুন।"},
    )
    # Bank / Mobile Banking account of the payment method (Banks Setup); filled by the page for the pay mode
    pay_account = forms.CharField(required=False, label="Bank / Account")

    class Meta:
        model = LoanTransaction
        fields = [
            "org_id", "branch_id", "employee",
            "amount", "transaction_date", "payment_method",
            "reference_no", "remarks",
        ]
        # ── NOTE: payment_branch_id ইচ্ছাকৃতভাবে এই list-এ নাই।
        # এটা user কে দিয়ে সিলেক্ট করানো হয় না — save() এ automatically
        # authenticated user এর branch_id থেকে বসানো হয় (নিচে দেখুন)। ──
        widgets = {
            "transaction_date": forms.DateInput(attrs={"type": "date"}),
            "remarks": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        # ── view থেকে request.user পাস করা হবে ──
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        # ── Payment Method বাধ্যতামূলক: pay mode ছাড়া loan save হলে Cash on hand, Day Close, report আর accounts
        #    আলাদা আলাদা হিসাব করতো (accounts এ Cash ধরতো, report/cash on hand এ ধরতো না) ──
        self.fields["payment_method"].required = True
        self.fields["payment_method"].error_messages["required"] = "Payment Method নির্বাচন করুন।"

        # ── user অনুযায়ী org_id queryset সীমিত করা ──
        self.fields["org_id"].queryset = get_org_queryset(self.user)

        # ── non-superuser এর জন্য org dropdown lock/preset করা ──
        if self.user is not None and not getattr(self.user, "is_superuser", False) \
                and getattr(self.user, "org_id", None) is not None and not self.is_bound \
                and not (self.instance and self.instance.pk):
            self.fields["org_id"].initial = self.user.org_id
            self.fields["org_id"].widget.attrs["disabled"] = True

        # ── org_id অনুযায়ী branch_id queryset dynamically সেট করা ──
        org_id = self._get_org_id_for_branch_filter()
        if org_id:
            self.fields["branch_id"].queryset = branchslist.objects.filter(
                is_active=True, org_id=org_id
            )
        elif self.instance and self.instance.pk and self.instance.branch_id_id:
            self.fields["branch_id"].queryset = branchslist.objects.filter(
                pk=self.instance.branch_id_id, is_active=True
            )

        # ── non-superuser এর জন্য employee queryset ও নিজের org-এ সীমিত ──
        if self.user is not None and not getattr(self.user, "is_superuser", False) \
                and getattr(self.user, "org_id", None) is not None:
            self.fields["employee"].queryset = employeelst.objects.filter(
                is_active=True, org_id=self.user.org_id
            )

    def _get_org_id_for_branch_filter(self):
        if self.is_bound and self.data.get("org_id"):
            try:
                return int(self.data.get("org_id"))
            except (ValueError, TypeError):
                return None
        if self.instance and self.instance.pk and self.instance.org_id_id:
            return self.instance.org_id_id
        if self.user is not None and not getattr(self.user, "is_superuser", False) \
                and getattr(self.user, "org_id", None) is not None:
            return self.user.org_id
        return None

    def clean(self):
        cleaned = super().clean()

        # ── org_id dropdown disabled থাকলে POST data-তে আসে না, তাই user এর org থেকে বসানো ──
        if self.user is not None and not getattr(self.user, "is_superuser", False) \
                and getattr(self.user, "org_id", None) is not None \
                and not cleaned.get("org_id"):
            try:
                cleaned["org_id"] = organizationlst.objects.get(
                    pk=self.user.org_id, is_active=True
                )
                self.cleaned_data["org_id"] = cleaned["org_id"]
            except organizationlst.DoesNotExist:
                pass

        org = cleaned.get("org_id")
        branch = cleaned.get("branch_id")
        employee = cleaned.get("employee")

        # নির্বাচিত branch টি নির্বাচিত org এর অধীনেই আছে কিনা যাচাই
        if org and branch and branch.org_id_id != org.pk:
            self.add_error("branch_id", "নির্বাচিত Branch টি নির্বাচিত Organization এর অধীনে নয়।")

        # ── security: non-superuser যেন অন্য org-এর employee এর জন্য loan তৈরি করতে না পারে ──
        if self.user is not None and not getattr(self.user, "is_superuser", False) \
                and getattr(self.user, "org_id", None) is not None \
                and employee and employee.org_id_id != self.user.org_id:
            self.add_error("employee", "এই Employee আপনার Organization এর অধীনে নয়।")

        # ── Bank / Mobile Banking account of the payment method (logged-in user's org / branch) ──
        bank, mb = None, None
        mode = cleaned.get("payment_method")
        if mode:
            from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
            acc_org, acc_branch = user_org_branch(self.user, getattr(org, "pk", None), getattr(branch, "pk", None))
            try:
                bank, mb, _label = resolve_pay_account(acc_org, acc_branch, mode, cleaned.get("pay_account"), required=True)
            except ValueError as e:
                self.add_error("pay_account", str(e))
        self.instance.bank_id = bank
        self.instance.mb_account_id = mb

        return cleaned

    def save(self, commit=True, *, user=None, session=None):
        obj = super().save(commit=False)
        is_new = obj._state.adding
        if is_new:
            obj.ss_creator = user
            obj.ss_created_session = session
        obj.ss_modifier = user
        obj.ss_modified_session = session

        # ------------------------------------------------------------
        # NEW (Requirement #1): payment_branch_id সবসময় authenticate
        # user এর branch_id থেকে বসবে — ADD এবং EDIT দুই ক্ষেত্রেই,
        # user manually এটা সিলেক্ট করতে পারবে না (form field নেই)।
        # user.branch_id একটা plain BigIntegerField (FK না), তাই সরাসরি
        # payment_branch_id_id এ assign করা হচ্ছে।
        # ------------------------------------------------------------
        if user is not None and getattr(user, "branch_id", None) is not None:
            obj.payment_branch_id_id = user.branch_id

        if commit:
            obj.save()
        return obj


# ==========================================================
# Loan Disbursement
# ==========================================================
class LoanDisbursementForm(BaseLoanForm):
    def save(self, commit=True, *, user=None, session=None):
        obj = super().save(commit=False, user=user, session=session)
        obj.loan_type = LoanType.LOAN_DISBURSEMENT
        if commit:
            obj.save()
        return obj


# ==========================================================
# Loan Repayment (manual — SALARY_DEDUCTION নয়)
# ==========================================================
class LoanRepaymentForm(BaseLoanForm):
    loan_ref = forms.ModelChoiceField(
        queryset=LoanTransaction.objects.filter(
            loan_type=LoanType.LOAN_DISBURSEMENT, is_active=True
        ),
        required=True,
        label="Loan (Disbursement)",
        error_messages={"required": "কোন Loan এর বিপরীতে Repayment হচ্ছে তা নির্বাচন করুন।"},
    )

    class Meta(BaseLoanForm.Meta):
        fields = BaseLoanForm.Meta.fields + ["loan_ref"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # ── non-superuser এর জন্য loan_ref dropdown-ও নিজের org-এ সীমিত ──
        if self.user is not None and not getattr(self.user, "is_superuser", False) \
                and getattr(self.user, "org_id", None) is not None:
            self.fields["loan_ref"].queryset = LoanTransaction.objects.filter(
                loan_type=LoanType.LOAN_DISBURSEMENT, is_active=True,
                org_id=self.user.org_id,
            )

    def clean(self):
        cleaned = super().clean()
        loan_ref = cleaned.get("loan_ref")
        amount = cleaned.get("amount")
        employee = cleaned.get("employee")

        if loan_ref and employee and loan_ref.employee_id != employee.pk:
            self.add_error("loan_ref", "নির্বাচিত Loan টি এই Employee এর নয়।")

        if loan_ref and amount:
            exclude_pk = self.instance.pk if self.instance and self.instance.pk else None
            qs = loan_ref.repayments.filter(is_active=True)
            if exclude_pk:
                qs = qs.exclude(pk=exclude_pk)
            repaid = qs.aggregate(s=Sum("amount"))["s"] or 0
            outstanding = loan_ref.amount - repaid
            if amount > outstanding:
                self.add_error("amount", f"Amount সর্বোচ্চ {outstanding} এর বেশি হতে পারবে না।")

        return cleaned

    def save(self, commit=True, *, user=None, session=None):
        obj = super().save(commit=False, user=user, session=session)
        obj.loan_type = LoanType.LOAN_REPAYMENT
        if commit:
            obj.save()
        return obj