from django.db import models, transaction
from decimal import Decimal
from organizations.models import branchslist, organizationlst
from django.contrib.auth import get_user_model
User = get_user_model()

# ─────────────────────────────────────────────────────────────────────────────
#  EMPLOYEE MODEL
# ─────────────────────────────────────────────────────────────────────────────

GENDER_CHOICES = [
    ('male', 'Male'),
    ('female', 'Female'),
    ('other', 'Other'),
]

BLOOD_GROUP_CHOICES = [
    ('A+', 'A+'), ('A-', 'A-'),
    ('B+', 'B+'), ('B-', 'B-'),
    ('AB+', 'AB+'), ('AB-', 'AB-'),
    ('O+', 'O+'), ('O-', 'O-'),
]

MARITAL_CHOICES = [
    ('single', 'Single'),
    ('married', 'Married'),
    ('divorced', 'Divorced'),
    ('widowed', 'Widowed'),
]


class employeelst(models.Model):
    emp_id = models.BigAutoField(primary_key=True, default=200100000000, editable=False)
    emp_code = models.CharField(max_length=50, null=True, blank=True, unique=True)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2employeelst', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2employeelst', on_delete=models.DO_NOTHING)

    # Personal info
    first_name = models.CharField(max_length=100, null=True, blank=True)
    last_name = models.CharField(max_length=100, null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, null=True, blank=True)
    blood_group = models.CharField(max_length=5, choices=BLOOD_GROUP_CHOICES, null=True, blank=True)
    marital_status = models.CharField(max_length=10, choices=MARITAL_CHOICES, null=True, blank=True)
    nid_no = models.CharField(max_length=50, null=True, blank=True)
    passport_no = models.CharField(max_length=50, null=True, blank=True)
    photo = models.ImageField(upload_to='employee_photos/', max_length=255, null=True, blank=True)

    # Contact info
    personal_email = models.CharField(max_length=200, null=True, blank=True)
    official_email = models.CharField(max_length=200, null=True, blank=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    emergency_phone = models.CharField(max_length=20, null=True, blank=True)
    present_address = models.CharField(max_length=500, null=True, blank=True)
    permanent_address = models.CharField(max_length=500, null=True, blank=True)

    # Job info
    designation = models.CharField(max_length=200, null=True, blank=True)
    department = models.CharField(max_length=200, null=True, blank=True)
    joining_date = models.DateField(null=True, blank=True)
    basic_salary = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=0)
    is_active = models.BooleanField(default=True)

    # Audit fields
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2emp', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=2300000000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2emp', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=2400000000000, editable=False)

    def save(self, *args, **kwargs):
        # FIX: previous version read `.latest(...)` three times with NO lock,
        # so two concurrent requests could both compute the same "next id" /
        # "next session" and collide (IntegrityError) or silently desync the
        # session counters. We now do the read-and-increment inside an
        # atomic block with select_for_update() on the single latest row,
        # so concurrent creates are serialized instead of racing.
        if self._state.adding:
            with transaction.atomic():
                last = (
                    employeelst.objects.select_for_update()
                    .order_by('-emp_id')
                    .first()
                )
                if last is not None:
                    self.emp_id = int(last.emp_id) + 1
                    self.ss_created_session = int(last.ss_created_session or 2300000000000) + 1
                    self.ss_modified_session = int(last.ss_modified_session or 2400000000000) + 1
                super().save(*args, **kwargs)
        else:
            super().save(*args, **kwargs)

    @property
    def full_name(self):
        return f"{self.first_name or ''} {self.last_name or ''}".strip()

    def __str__(self):
        return f"{self.full_name} [{self.emp_code}]"

    class Meta:
        db_table = 'employeelst'
        ordering = ['-emp_id']


# ─────────────────────────────────────────────────────────────────────────────
#  SALARY MODEL
# ─────────────────────────────────────────────────────────────────────────────

MONTH_CHOICES = [
    (1, 'January'), (2, 'February'), (3, 'March'),
    (4, 'April'), (5, 'May'), (6, 'June'),
    (7, 'July'), (8, 'August'), (9, 'September'),
    (10, 'October'), (11, 'November'), (12, 'December'),
]

SALARY_TYPE_CHOICES = [
    ('monthly', 'Monthly Salary'),
    ('advance', 'Advance'),
    ('bonus', 'Bonus'),
    ('incentive', 'Incentive'),
    ('allowance', 'Allowance'),
    ('other', 'Other'),
]

class PaymentMethod(models.IntegerChoices):
    CASH = 1, "Cash"
    CHEQUE = 2, "Cheque"
    DEBIT_CARD = 3, "Debit Card"
    CREDIT_CARD = 4, "Credit Card"
    BKASH = 5, "Bkash"
    NAGAD = 6, "Nagad"
    UPAY = 7, "Upay"
    UCASH = 8, "UCash"
    BANK_DEPOSIT = 9, "Bank Deposit"


class employeesalary(models.Model):
    salary_id = models.BigAutoField(primary_key=True, default=300100000000, editable=False)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2salary', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2salary', on_delete=models.DO_NOTHING)
    payment_branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='payment_branch_id2salary', on_delete=models.DO_NOTHING)
    cash_point_ref = models.BigIntegerField(null=True, blank=True, editable=False, db_index=True)  # Accounts > Cash Points (fa_cash_point.id)
    emp_id = models.ForeignKey(employeelst, null=True, blank=True, related_name='emp_id2salary', on_delete=models.DO_NOTHING)
    #
    salary_year = models.IntegerField(null=True, blank=True)
    salary_month = models.IntegerField(choices=MONTH_CHOICES, null=True, blank=True)
    salary_type = models.CharField(max_length=20, choices=SALARY_TYPE_CHOICES, default='monthly')
    payment_mode = models.IntegerField(choices=PaymentMethod.choices, null=True, blank=True)
    payment_date = models.DateField(null=True, blank=True)
    # bank / mobile banking account (Banks Setup) the salary was paid from (Cheque / Card / Bank Deposit / Bkash ...)
    bank_id = models.ForeignKey('bank_setup.bank_lists', null=True, blank=True, related_name='bank_id2salary', on_delete=models.DO_NOTHING)
    mb_account_id = models.ForeignKey('bank_setup.mobile_bank_accounts', null=True, blank=True, related_name='mb_account2salary', on_delete=models.DO_NOTHING)

    # ── NEW: HISTORICAL SNAPSHOT OF THE EMPLOYEE'S BASIC SALARY ──────────
    # FIX: Reports were comparing every salary row against the employee's
    # CURRENT/LIVE `employeelst.basic_salary`. That means if an employee's
    # basic_salary is later changed (increment/promotion), every OLD salary
    # row's "Due" calculation silently changes too, even though nothing
    # about that old, already-settled month actually changed.
    #
    # `actual_basic_salary` freezes what the employee's basic_salary WAS at
    # the moment this row was first created (see save() below). All Due /
    # reporting calculations must use THIS field, not the live
    # employeelst.basic_salary, so that historical rows stay accurate no
    # matter what happens to the employee's basic_salary afterwards.
    #
    # null=True because: (a) it is only meaningful for salary_type rows
    # that actually represent basic-salary payment, and (b) rows created
    # before this field existed won't have it — see the backfill data
    # migration, and the "fallback to live value" note in hrm_report/views.py
    # for how legacy rows are handled.
    # editable=False: this must never be hand-typed on a form; it is only
    # ever auto-populated by save() at creation time.
    actual_basic_salary = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False,
        help_text=(
            "Snapshot of employeelst.basic_salary at the moment this salary "
            "row was created. Auto-populated; do not edit. Used for Due "
            "calculations so later basic_salary changes don't rewrite history."
        ),
    )

    # Salary breakdown
    basic_amount        = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    house_rent          = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    medical_allowance   = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    transport_allowance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    other_allowance     = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # ── BONUS: stored separately; excluded from basic-salary cap check ──────
    bonus               = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gross_salary        = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Deductions
    income_tax          = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    provident_fund      = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    loan_deduction       = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    other_deduction     = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_deduction     = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    #
    net_salary          = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    remarks             = models.CharField(max_length=500, null=True, blank=True)
    is_active           = models.BooleanField(default=True)
    # Audit fields
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2salary', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=3300000000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2salary', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=3400000000000, editable=False)

    def save(self, *args, **kwargs):
        # Coerce None → 0 before arithmetic
        self.basic_amount        = self.basic_amount        or Decimal('0')
        self.house_rent          = self.house_rent          or Decimal('0')
        self.medical_allowance   = self.medical_allowance   or Decimal('0')
        self.transport_allowance = self.transport_allowance or Decimal('0')
        self.other_allowance     = self.other_allowance     or Decimal('0')
        self.bonus               = self.bonus               or Decimal('0')
        self.income_tax          = self.income_tax          or Decimal('0')
        self.provident_fund      = self.provident_fund      or Decimal('0')
        self.loan_deduction      = self.loan_deduction      or Decimal('0')
        self.other_deduction     = self.other_deduction     or Decimal('0')

        # ── NEW: freeze the employee's basic_salary at creation time ──────
        # Only ever set once, when the row is first created, and only if
        # nothing was explicitly passed in already. Never overwritten on
        # later edits, so this stays a true point-in-time snapshot even if
        # someone corrects other fields on this row afterwards.
        if self._state.adding and self.actual_basic_salary is None and self.emp_id_id:
            emp = self.emp_id  # may trigger one query if not already cached
            self.actual_basic_salary = getattr(emp, 'basic_salary', None) or Decimal('0')

        # gross_salary = allowances only (bonus excluded so cap-check stays clean)
        self.gross_salary = (
            self.basic_amount + self.house_rent + self.medical_allowance +
            self.transport_allowance + self.other_allowance
        )
        self.total_deduction = self.income_tax + self.provident_fund + self.other_deduction + self.loan_deduction

        # net_salary includes bonus on top of gross
        self.net_salary = self.gross_salary + self.bonus - self.total_deduction

        # FIX: same race-condition issue as employeelst.save() — the old code
        # read `.latest(...)` three separate times with no lock. Now uses a
        # single select_for_update() read inside an atomic block.
        if self._state.adding:
            with transaction.atomic():
                last = (
                    employeesalary.objects.select_for_update()
                    .order_by('-salary_id')
                    .first()
                )
                if last is not None:
                    self.salary_id = int(last.salary_id) + 1
                    self.ss_created_session = int(last.ss_created_session or 3300000000000) + 1
                    self.ss_modified_session = int(last.ss_modified_session or 3400000000000) + 1
                super().save(*args, **kwargs)
        else:
            super().save(*args, **kwargs)

    @property
    def month_name(self):
        return dict(MONTH_CHOICES).get(self.salary_month, '')

    def __str__(self):
        return f"{self.emp_id} | {self.month_name} {self.salary_year} | {self.net_salary}"

    class Meta:
        db_table = 'employeesalary'
        ordering = ['-salary_year', '-salary_month', '-salary_id']