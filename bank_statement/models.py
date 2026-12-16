from django.db import models
from datetime import datetime
from django.utils import timezone
from pytz import timezone as tz
from organizations.models import branchslist, organizationlst
from bank_setup.models import bank_lists
from django.contrib.auth import get_user_model
User = get_user_model()

# Create your models here.
class daily_bank_statement(models.Model):
    deposit_id = models.BigAutoField(primary_key=True, default=1555000000000, editable=False)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2bankstatement', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2bankstatement', on_delete=models.DO_NOTHING)
    sub_branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='sub_branch_id2bankstatement', on_delete=models.DO_NOTHING)
    main_branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='main_branch_id2bankstatement', on_delete=models.DO_NOTHING)
    cash_point_ref = models.BigIntegerField(null=True, blank=True, editable=False, db_index=True)  # Accounts > Cash Points (fa_cash_point.id)
    # Deposit at Main Branch rows: deposit_id of the "Deposit Received" row the main branch made for it (None = still waiting).
    # Deposit Received rows: deposit_id of the sub branch deposit it receives.
    received_ref = models.BigIntegerField(null=True, blank=True, db_index=True)
    bank_id = models.ForeignKey(bank_lists, null=True, blank=True, related_name='bank_id2bankstatement', on_delete=models.DO_NOTHING)
    deposits_amt = models.FloatField(default=0, blank=True)
    types_deposit = models.CharField(max_length=50, null=True, blank=True)
    pay_methord = models.CharField(max_length=50, null=True, blank=True)
    deposit_reason = models.CharField(max_length=250, null=True, blank=True)
    deposit_date = models.DateField(null=True, blank=True)
    is_bank_statement = models.BooleanField(default=False)
    is_branch_deposit = models.BooleanField(default=False)
    is_branch_deposit_receive = models.BooleanField(default=False)
    # Day Close > Cash Transfer (Shop to Home): cash the owner takes home from the drawer. Not a bank deposit (no bank_id).
    is_home_transfer = models.BooleanField(default=False, db_index=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2bankstatement', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(editable=False, null=True, blank=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1686000000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2bankstatement', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=148830000000, editable=False)

    
    def save(self, *args, **kwargs):
        if self._state.adding:
            dhaka_tz = tz('Asia/Dhaka')
            self.ss_created_on = timezone.now().astimezone(dhaka_tz)

            # Autoincrement IDs and session fields
            last_order = daily_bank_statement.objects.latest('deposit_id') if daily_bank_statement.objects.exists() else None
            last_user_session = daily_bank_statement.objects.latest('ss_created_session') if daily_bank_statement.objects.exists() else None
            last_modifier_session = daily_bank_statement.objects.latest('ss_modified_session') if daily_bank_statement.objects.exists() else None

            self.deposit_id = last_order.deposit_id + 1 if last_order else 1555000000000
            self.ss_created_session = last_user_session.ss_created_session + 1 if last_user_session else 1686000000000
            self.ss_modified_session = last_modifier_session.ss_modified_session + 1 if last_modifier_session else 148830000000

        super().save(*args, **kwargs)


    def __str__(self):
        return str(self.deposit_id)


def _as_date(v):
    """date / datetime / 'YYYY-MM-DD' -> date (None stays None)."""
    if v is None or v == '':
        return None
    if isinstance(v, datetime):
        return timezone.localtime(v).date() if timezone.is_aware(v) else v.date()
    if isinstance(v, str):
        return datetime.strptime(v[:10], '%Y-%m-%d').date()
    return v


def _after_close():
    """True while an admin's After Day Close request runs (finance_accounts.afterclose): cash on hand must not change."""
    try:
        from finance_accounts.stamp import after_close
        return after_close() is not None
    except Exception:
        return False


class CashOnHandsQuerySet(models.QuerySet):
    """
    cash_on_hands ekhon DATE-WISE: protiti org + branch + cash_date er jonno ekta row.
    Row er on_hand_cash = oi diner NET cash movement (cash in - cash out, Day Close adjustment shoho).

      * Kono date e balance  = oi date porjonto sob row er SUM
      * Date range er value  = range er bhitorer row gulor SUM

    Purono code shob jaygay  cash_on_hands.objects.get_or_create(org_id=..., branch_id=...)  kore
    F('on_hand_cash') +/- amount kore. cash_date na dile ekhane AJKER date boshano hoy, tai shei
    code gulo bina change e ajker row te likhbe (row na thakle notun row toiri hobe).
    """

    def update(self, **kwargs):
        # After Day Close (admin works after the branch's Day Close): the drawer was already counted, so the cash
        # movement of the request is not written; other columns still update
        if _after_close() and 'on_hand_cash' in kwargs:
            kwargs.pop('on_hand_cash')
            if not kwargs:
                return 0
        return super().update(**kwargs)

    def _with_today(self, kwargs):
        if 'cash_date' not in kwargs and 'cash_date__exact' not in kwargs:
            kwargs['cash_date'] = timezone.localdate()
        return kwargs

    def get_or_create(self, defaults=None, **kwargs):
        return super().get_or_create(defaults=defaults, **self._with_today(kwargs))

    def update_or_create(self, defaults=None, **kwargs):
        return super().update_or_create(defaults=defaults, **self._with_today(kwargs))

    def for_branch(self, org_id, branch_id):
        return self.filter(org_id=org_id, branch_id=branch_id)

    def in_range(self, org_id, branch_id, date_from, date_to=None):
        """Rows of a date range (both ends included)."""
        d1 = _as_date(date_from)
        d2 = _as_date(date_to) or d1
        if d1 and d2 and d1 > d2:
            d1, d2 = d2, d1
        return self.for_branch(org_id, branch_id).filter(cash_date__range=(d1, d2))

    def range_total(self, org_id, branch_id, date_from, date_to=None):
        """SUM of on_hand_cash in a date range."""
        return float(self.in_range(org_id, branch_id, date_from, date_to).aggregate(t=models.Sum('on_hand_cash'))['t'] or 0)

    def balance(self, org_id, branch_id, upto=None, before=None):
        """Cash on hand balance: SUM of every row up to (and including) `upto`, or strictly before `before`.
        No date given -> all rows (the current balance)."""
        qs = self.for_branch(org_id, branch_id)
        if upto is not None:
            qs = qs.filter(cash_date__lte=_as_date(upto))
        if before is not None:
            qs = qs.filter(cash_date__lt=_as_date(before))
        return float(qs.aggregate(t=models.Sum('on_hand_cash'))['t'] or 0)


class cash_on_hands(models.Model):
    on_cash_id = models.BigAutoField(primary_key=True, default=122122000000, editable=False)
    on_hand_cash = models.FloatField(default=0, blank=True)   # NET cash movement of cash_date (not a running balance)
    cash_date = models.DateField(default=timezone.localdate, db_index=True)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2on_cash_hand', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2on_cash_hand', on_delete=models.DO_NOTHING)

    objects = CashOnHandsQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['org_id', 'branch_id', 'cash_date'], name='uniq_cash_on_hands_org_branch_date'),
        ]

    def __str__(self):
        return '%s (%s)' % (self.on_cash_id, self.cash_date)

    def save(self, *args, **kwargs):

        if _after_close():
            # After Day Close: cash on hand is not touched (a new row is kept at 0, an old row is left as it is)
            if not self._state.adding:
                if self.pk:
                    self.on_hand_cash = cash_on_hands.objects.filter(pk=self.pk).values_list('on_hand_cash', flat=True).first() or 0
                return
            self.on_hand_cash = 0

        on_cash_data = cash_on_hands.objects.all()

        if on_cash_data.exists() and self._state.adding:
            last_orderdtl = on_cash_data.latest('on_cash_id')
            self.on_cash_id = int(last_orderdtl.on_cash_id) + 1

        super().save(*args, **kwargs)
