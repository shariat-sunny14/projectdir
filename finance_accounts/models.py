"""Accounts module: new tables only.

Nothing here copies the billing data. Bills, collections, purchases, expenses, salary and loans stay in their own
tables; posting.py turns them into debit / credit lines on the chart of accounts every time a report runs, so the
ledger can never drift from the billing screens. The tables below hold only what the billing software does not have
yet: the chart of accounts, manual journal vouchers, the daily cash book (day open / day close), cashier counter
sessions and the bKash / card verification ticks.

org / branch are kept as plain ids (like user.org_id / user.branch_id) so this app has no migration dependency on
the other apps.
"""
from django.conf import settings
from django.db import models

USER = settings.AUTH_USER_MODEL
MONEY = dict(max_digits=14, decimal_places=2, default=0)


class AccountSettings(models.Model):
    org_id = models.BigIntegerField(unique=True)
    # When on: no sale / collection until the day is opened and the cashier opened a counter, and the previous day must be closed.
    enforce_cash_session = models.BooleanField(default=False)
    # When on: after a branch's Day Close an admin (is_staff / superuser) may still save collections and payments paid
    # fully by a non-cash pay mode (cheque, card, bKash, Nagad, Upay, uCash, bank deposit). Cash stays locked.
    noncash_after_close = models.BooleanField(default=False)
    updated_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    updated_on = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'fa_settings'


class BranchLock(models.Model):
    """Billing lock per branch. A branch with no row follows its organization's AccountSettings."""
    org_id = models.BigIntegerField(db_index=True)
    branch_id = models.BigIntegerField(unique=True)
    enforce_cash_session = models.BooleanField(default=False)
    updated_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    updated_on = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'fa_branch_lock'


class GlAccount(models.Model):
    """Chart of accounts. Groups only add up; postings go to leaves. system_key ties an account to the posting rules."""
    ASSET, LIABILITY, EQUITY, INCOME, EXPENSE = 'ASSET', 'LIABILITY', 'EQUITY', 'INCOME', 'EXPENSE'
    NATURES = [(ASSET, 'Asset'), (LIABILITY, 'Liability'), (EQUITY, 'Equity'), (INCOME, 'Income'), (EXPENSE, 'Expense')]
    org_id = models.BigIntegerField(db_index=True)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=150)
    nature = models.CharField(max_length=9, choices=NATURES)
    parent = models.ForeignKey('self', null=True, blank=True, related_name='children', on_delete=models.PROTECT)
    is_group = models.BooleanField(default=False)
    system_key = models.CharField(max_length=40, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=250, blank=True, default='')

    class Meta:
        db_table = 'fa_gl_account'
        ordering = ['code']
        unique_together = [('org_id', 'code'), ('org_id', 'system_key')]

    @property
    def debit_normal(self):
        return self.nature in (self.ASSET, self.EXPENSE)

    def __str__(self):
        return '%s %s' % (self.code, self.name)


class JournalVoucher(models.Model):
    """Manual journal: for what the billing screens cannot record (owner drawings, bKash to bank, depreciation, corrections)."""
    DRAFT, POSTED, CANCELLED = 'DRAFT', 'POSTED', 'CANCELLED'
    org_id = models.BigIntegerField(db_index=True)
    branch_id = models.BigIntegerField(db_index=True)
    no = models.CharField(max_length=30)
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=9, default=DRAFT, db_index=True)
    narration = models.CharField(max_length=300, blank=True, default='')
    ref_no = models.CharField(max_length=60, blank=True, default='')
    amount = models.DecimalField(**MONEY)
    reversal_of = models.OneToOneField('self', null=True, blank=True, related_name='reversed_by', on_delete=models.PROTECT)
    reason = models.CharField(max_length=250, blank=True, default='')
    created_by = models.ForeignKey(USER, null=True, related_name='+', on_delete=models.DO_NOTHING)
    created_on = models.DateTimeField(auto_now_add=True)
    posted_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    posted_on = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'fa_jv'
        ordering = ['-date', '-id']
        unique_together = ('org_id', 'no')


class JournalLine(models.Model):
    voucher = models.ForeignKey(JournalVoucher, related_name='lines', on_delete=models.CASCADE)
    line_no = models.PositiveSmallIntegerField(default=1)
    account = models.ForeignKey(GlAccount, related_name='lines', on_delete=models.PROTECT)
    debit = models.DecimalField(**MONEY)
    credit = models.DecimalField(**MONEY)
    narration = models.CharField(max_length=250, blank=True, default='')

    class Meta:
        db_table = 'fa_jv_line'
        ordering = ['voucher_id', 'line_no']


class DayBook(models.Model):
    """One row per branch per business day: opened with the cash carried from yesterday (+ any extra cash brought in),
    closed with a count of the drawer. The counted cash is what tomorrow opens with."""
    OPEN, CLOSED = 'OPEN', 'CLOSED'
    CAPITAL, BANK, OTHER = 'CAPITAL', 'BANK', 'OTHER'
    SOURCES = [(CAPITAL, 'Owner / capital'), (BANK, 'Bank withdrawal'), (OTHER, 'Other')]
    org_id = models.BigIntegerField(db_index=True)
    branch_id = models.BigIntegerField(db_index=True)
    cash_point_id = models.BigIntegerField(default=0, db_index=True)   # fa_cash_point.id; 0 = branch-wide day (branch without cash points)
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=6, default=OPEN, db_index=True)
    carry_forward = models.DecimalField(**MONEY)          # yesterday's counted closing cash
    extra_cash = models.DecimalField(**MONEY)             # cash brought in before billing starts
    extra_source = models.CharField(max_length=8, choices=SOURCES, blank=True, default='')
    extra_bank_id = models.BigIntegerField(null=True, blank=True)   # bank_setup.bank_lists, when the extra came from a bank
    extra_note = models.CharField(max_length=250, blank=True, default='')
    opening_cash = models.DecimalField(**MONEY)
    # First day only: drawer cash (carry_forward) minus the cash balance the ledger had built from the old data.
    # Posted as an opening adjustment so the ledger's cash equals the real drawer from the first day on.
    opening_adjust = models.DecimalField(**MONEY)
    opened_by = models.ForeignKey(USER, null=True, related_name='+', on_delete=models.DO_NOTHING)
    opened_on = models.DateTimeField(null=True, blank=True)
    cash_in = models.DecimalField(**MONEY)
    cash_out = models.DecimalField(**MONEY)
    expected = models.DecimalField(**MONEY)
    counted = models.DecimalField(**MONEY)
    difference = models.DecimalField(**MONEY)
    denominations = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=250, blank=True, default='')
    closed_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    closed_on = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    reopened_on = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.CharField(max_length=250, blank=True, default='')
    # Cash Closing Review: the manager accepts the closed day (count, deposit, difference)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    reviewed_on = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=250, blank=True, default='')

    class Meta:
        db_table = 'fa_day_book'
        ordering = ['-date']
        unique_together = ('branch_id', 'cash_point_id', 'date')


class CashSession(models.Model):
    """A cashier's counter for the day: opened with a float, closed with a count, reviewed by the manager."""
    OPEN, CLOSED, REVIEWED = 'OPEN', 'CLOSED', 'REVIEWED'
    org_id = models.BigIntegerField(db_index=True)
    branch_id = models.BigIntegerField(db_index=True)
    date = models.DateField(db_index=True)
    no = models.CharField(max_length=30)
    user = models.ForeignKey(USER, related_name='fa_cash_sessions', on_delete=models.DO_NOTHING)
    counter = models.CharField(max_length=60, blank=True, default='')
    cash_point_id = models.BigIntegerField(null=True, blank=True, db_index=True)   # fa_cash_point.id the cashier bills from
    opened_on = models.DateTimeField()
    opening_float = models.DecimalField(**MONEY)
    closed_on = models.DateTimeField(null=True, blank=True)
    cash_in = models.DecimalField(**MONEY)
    cash_out = models.DecimalField(**MONEY)
    expected = models.DecimalField(**MONEY)
    counted = models.DecimalField(**MONEY)
    difference = models.DecimalField(**MONEY)
    noncash = models.JSONField(default=dict, blank=True)   # {pay mode: amount} taken by bKash / card / cheque in the session
    denominations = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=250, blank=True, default='')
    status = models.CharField(max_length=8, default=OPEN, db_index=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    reviewed_on = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=250, blank=True, default='')

    class Meta:
        db_table = 'fa_cash_session'
        ordering = ['-opened_on']
        unique_together = ('branch_id', 'no')


class NonCashCheck(models.Model):
    """Manager's tick that a bKash / Nagad / card / cheque receipt really reached the account."""
    VERIFIED, DISPUTED = 'VERIFIED', 'DISPUTED'
    SRC_PAYMENT, SRC_WOCOLL = 'PAY', 'WOC'     # item_pos.payment_list, item_pos.without_invoice_collection
    src = models.CharField(max_length=4)
    src_id = models.BigIntegerField()
    status = models.CharField(max_length=9, db_index=True)
    note = models.CharField(max_length=250, blank=True, default='')
    checked_by = models.ForeignKey(USER, null=True, related_name='+', on_delete=models.DO_NOTHING)
    checked_on = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'fa_noncash_check'
        unique_together = ('src', 'src_id')


class CashPoint(models.Model):
    """A billing counter of a branch (Main Counter, Pharmacy Counter ...). Set up here, given to users, picked in the billing form.
    Day open / close, cashier sessions and cash entries are kept per cash point."""
    org_id = models.BigIntegerField(db_index=True)
    branch_id = models.BigIntegerField(db_index=True)
    code = models.CharField(max_length=20, blank=True, default='')
    name = models.CharField(max_length=80)
    store_id = models.BigIntegerField(null=True, blank=True)   # stock store the counter sells from (store_setup.store)
    forms = models.CharField(max_length=200, blank=True, default='')   # comma separated form keys this cash point is for; empty = every form
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, related_name='+', on_delete=models.DO_NOTHING)
    created_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'fa_cash_point'
        unique_together = (('branch_id', 'name'),)
        ordering = ('branch_id', 'name')

    def __str__(self):
        return self.name


class CashPointStore(models.Model):
    """A cash point can sell from several stores; billing offers one choice per connected store."""
    cash_point = models.ForeignKey(CashPoint, related_name='stores', on_delete=models.CASCADE)
    store_id = models.BigIntegerField(db_index=True)
    is_default = models.BooleanField(default=False)   # the store billing selects first for this cash point

    class Meta:
        db_table = 'fa_cash_point_store'
        unique_together = (('cash_point', 'store_id'),)


class CashPointAccess(models.Model):
    """Which user may use which cash point (billing, day open / close, cash session)."""
    cash_point = models.ForeignKey(CashPoint, related_name='access', on_delete=models.CASCADE)
    user = models.ForeignKey(USER, related_name='fa_cash_points', on_delete=models.CASCADE)
    is_default = models.BooleanField(default=False)

    class Meta:
        db_table = 'fa_cash_point_access'
        unique_together = (('cash_point', 'user'),)


class PaymentCorrection(models.Model):
    """Billing Service > Payment Correction: one row per change of a bill payment's pay mode / amount (item_pos.payment_list).
    Only a payment of today, before Day Close. The payment row itself is changed, so every report and the ledger (posting.py
    reads payment_list) follow it; this table keeps who changed what, when, and the old and new values."""
    org_id = models.BigIntegerField(db_index=True)
    branch_id = models.BigIntegerField(db_index=True)
    pay_id = models.BigIntegerField(db_index=True)          # item_pos.payment_list.pay_id
    inv_id = models.BigIntegerField(null=True, blank=True)  # item_pos.invoice_list.inv_id
    inv_no = models.CharField(max_length=30, blank=True, default='')
    pay_date = models.DateField(db_index=True)
    collection_mode = models.CharField(max_length=10, blank=True, default='')
    old_pay_mode = models.CharField(max_length=10, blank=True, default='')
    new_pay_mode = models.CharField(max_length=10, blank=True, default='')
    old_pay_amt = models.DecimalField(**MONEY)
    new_pay_amt = models.DecimalField(**MONEY)
    old_cashout_charge = models.DecimalField(**MONEY)
    new_cashout_charge = models.DecimalField(**MONEY)
    old_detail = models.JSONField(default=dict, blank=True)   # card info / mobile / reference / bank name / given / change before
    new_detail = models.JSONField(default=dict, blank=True)
    cash_change = models.DecimalField(**MONEY)                # + more cash in the drawer, - less (Cash on Hand was moved by this)
    reason = models.CharField(max_length=250)
    changed_by = models.ForeignKey(USER, null=True, related_name='+', on_delete=models.DO_NOTHING)
    changed_on = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'fa_payment_correction'
        ordering = ['-changed_on', '-id']


class AfterCloseEntry(models.Model):
    """After Day Close register. When an admin (is_admin / superuser) works after the branch's Day Close, every row the
    request creates, changes or deletes (bill, payment, refund, cancel, collection, GRN, transfer, chalan, carrying cost ...)
    is written here, so reports and the ledger can show it apart as 'After Day Close' and keep it out of the drawer cash.
    day_date is the closed day the entry belongs to; the billing row itself keeps its own date (the same day)."""
    CREATE, UPDATE, DELETE = 'create', 'update', 'delete'
    ACTIONS = [(CREATE, 'Created'), (UPDATE, 'Changed'), (DELETE, 'Deleted')]
    org_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    branch_id = models.BigIntegerField(db_index=True)
    day_date = models.DateField(db_index=True)
    user = models.ForeignKey(USER, null=True, related_name='+', on_delete=models.DO_NOTHING)
    model_label = models.CharField(max_length=100)      # app_label.model (lower case), e.g. item_pos.payment_list
    object_pk = models.CharField(max_length=64)
    action = models.CharField(max_length=10, choices=ACTIONS, default=CREATE)
    view = models.CharField(max_length=150, blank=True, default='')   # module.view that saved it
    created_on = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'fa_after_close_entry'
        ordering = ['-created_on', '-id']
        indexes = [models.Index(fields=['model_label', 'object_pk'], name='fa_ace_model_pk'),
                   models.Index(fields=['branch_id', 'day_date'], name='fa_ace_branch_day')]


class ClosedDayCorrection(models.Model):
    """Salary / loan entry changed after its day was closed (edit, delete, or a new entry dated into a closed day).
    The closed day stays exactly as it was counted; the change (new state minus old state) is counted on the date of the
    correction, as its own line 'Previous Day Salary / Loan Correction' (see closedday.py). before / after: the entry's
    money state (date, branch, pay mode, amount, ledger lines) just before and just after the change; null = did not exist."""
    org_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    branch_id = models.BigIntegerField(null=True, blank=True, db_index=True)   # branch of the new state (else the old one)
    date = models.DateField(db_index=True)                 # the day the change is counted in (the day it was made)
    model_label = models.CharField(max_length=100)         # hrm.employeesalary / loan_management.loantransaction
    object_pk = models.CharField(max_length=64)
    action = models.CharField(max_length=10, default='update')   # create / update / delete
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    user = models.ForeignKey(USER, null=True, related_name='+', on_delete=models.DO_NOTHING)
    created_on = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'fa_closed_day_correction'
        ordering = ['id']
        indexes = [models.Index(fields=['model_label', 'object_pk'], name='fa_cdc_model_pk')]
