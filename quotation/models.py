import re
from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import IntegrityError, models, transaction
from django.db.models import Max
from django.db.models.functions import Length
from django.utils import timezone

from item_pos.invoice_no import to_date
from item_setup.models import items
from organizations.models import branchslist, organizationlst
from others_setup.models import item_uom
from registrations.models import in_registrations

User = get_user_model()

DHAKA_TZ = ZoneInfo('Asia/Dhaka')

# quotation er status (payment er sathe kono somporko nai)
QUOTATION_STATUS = (
    ('pending', 'Pending'),
    ('sent', 'Sent'),
    ('accepted', 'Accepted'),
    ('rejected', 'Rejected'),
)


def dhaka_today():
    """Asia/Dhaka onujayi ajker date."""
    return datetime.now(DHAKA_TZ).date()


def next_quotation_no(branch_no, quotation_date):
    """
    Format: QT + branch_no + yymmdd + serial (kompokkhe 4 digit)
    Protiti prefix (branch_no + din) er serial 0001 theke shuru hoy.
    """
    prefix = f"QT{branch_no or ''}{quotation_date:%y%m%d}"
    last_no = (
        quotations.objects
        # quotation_no globally unique, tai shudhu prefix diye khoja hocche
        .filter(
            quotation_no__startswith=prefix,
            quotation_no__regex=rf'^{re.escape(prefix)}[0-9]{{4,}}$',
        )
        # 9999 er por 10000 jeno thik moto boro dhora hoy
        .order_by(Length('quotation_no').desc(), '-quotation_no')
        .values_list('quotation_no', flat=True)
        .first()
    )
    serial = int(last_no[len(prefix):]) + 1 if last_no else 1
    return f"{prefix}{serial:04d}"


def add_audit_update_fields(model, instance, kwargs):
    """Update er somoy ss_modified_session barano, update_fields thakleo."""
    last = model.objects.aggregate(modified=Max('ss_modified_session'))['modified']
    base = model._meta.get_field('ss_modified_session').default
    instance.ss_modified_session = (last or base) + 1

    update_fields = kwargs.get('update_fields')
    if update_fields:
        kwargs['update_fields'] = set(update_fields) | {
            'ss_modifier', 'ss_modified_on', 'ss_modified_session',
        }


# quotations table (header): client info + totals. Kono payment info nai, stock o kome na.
class quotations(models.Model):
    quotation_id = models.BigAutoField(primary_key=True, default=2000220020000, editable=False)
    quotation_no = models.CharField(max_length=30, null=True, blank=True)
    quotation_date = models.DateField(default=dhaka_today, db_index=True)
    valid_until = models.DateField(null=True, blank=True)
    #
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2quotation', on_delete=models.DO_NOTHING, db_index=True)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2quotation', on_delete=models.DO_NOTHING, db_index=True)
    # registered client hole (optional)
    reg_id = models.ForeignKey(in_registrations, null=True, blank=True, related_name='reg_id2quotation', on_delete=models.DO_NOTHING, db_index=True)
    # client info (print e jabe)
    customer_name = models.CharField(max_length=150, null=True, blank=True)
    company_name = models.CharField(max_length=150, null=True, blank=True)
    attention_to = models.CharField(max_length=150, null=True, blank=True)
    mobile_number = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    email = models.CharField(max_length=100, null=True, blank=True)
    address = models.CharField(max_length=300, null=True, blank=True)
    # quotation info
    subject = models.CharField(max_length=250, null=True, blank=True)
    reference_no = models.CharField(max_length=100, null=True, blank=True)
    terms_conditions = models.TextField(null=True, blank=True)
    remarks = models.CharField(max_length=300, null=True, blank=True)
    # totals (save er somoy hisab kore rakha hoy, list fast load er jonno)
    total_amount = models.FloatField(default=0, blank=True)       # sum(qty * rate)
    item_dis_amt = models.FloatField(default=0, blank=True)       # item wise discount er jogfol
    gross_dis_amt = models.FloatField(default=0, blank=True)      # puro quotation er discount
    vat_tax_per = models.FloatField(default=0, blank=True)
    vat_tax_amt = models.FloatField(default=0, blank=True)
    other_charge_name = models.CharField(max_length=100, null=True, blank=True)
    other_charge_amt = models.FloatField(default=0, blank=True)   # delivery / carrying / installation etc.
    net_amount = models.FloatField(default=0, blank=True)
    #
    status = models.CharField(max_length=20, choices=QUOTATION_STATUS, default='pending', db_index=True)
    is_cancel = models.BooleanField(default=False)

    # audit fields
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2quotation', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(editable=False, null=True, blank=True, db_index=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1444000000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2quotation', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True, db_index=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=155550000000, editable=False)

    class Meta:
        indexes = [
            models.Index(fields=['org_id', 'branch_id', 'quotation_date'], name='quotation_org_branch_date_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['quotation_no'], name='uniq_quotations_quotation_no'),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            add_audit_update_fields(quotations, self, kwargs)
            return super().save(*args, **kwargs)

        self.ss_created_on = timezone.now()
        self.quotation_date = to_date(self.quotation_date) if self.quotation_date else dhaka_today()
        auto_quotation_no = not self.quotation_no

        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                with transaction.atomic():
                    branch_no = None
                    if self.branch_id_id:
                        # Branch row lock: same branch er serial ek ek kore toiri hobe
                        branch_no = (
                            branchslist.objects.select_for_update()
                            .filter(pk=self.branch_id_id)
                            .values_list('branch_no', flat=True)
                            .first()
                        )

                    # Autoincrement ID and session fields
                    last = quotations.objects.aggregate(
                        pk_no=Max('quotation_id'),
                        created=Max('ss_created_session'),
                        modified=Max('ss_modified_session'),
                    )
                    self.quotation_id = (last['pk_no'] or 2000220020000) + 1
                    self.ss_created_session = (last['created'] or 1444000000000) + 1
                    self.ss_modified_session = (last['modified'] or 155550000000) + 1

                    if auto_quotation_no:
                        self.quotation_no = next_quotation_no(str(branch_no or '').strip(), self.quotation_date)

                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                if auto_quotation_no:
                    self.quotation_no = None
                if attempt == max_attempts - 1:
                    raise

    def __str__(self):
        return self.quotation_no or str(self.quotation_id)


# quotationDtls table (items)
class quotationDtls(models.Model):
    quotationdtl_id = models.BigAutoField(primary_key=True, default=1666660000000, editable=False)
    quotation_date = models.DateField(default=dhaka_today, db_index=True)
    # quotation delete hole tar item o delete hobe
    quotation_id = models.ForeignKey(quotations, null=True, blank=True, related_name='quotation_id2quotationdtl', on_delete=models.CASCADE, db_index=True)
    sl_no = models.IntegerField(default=0, blank=True)
    item_id = models.ForeignKey(items, null=True, blank=True, related_name='item_id2quotationdtl', on_delete=models.DO_NOTHING, db_index=True)
    item_no = models.CharField(max_length=100, blank=True, null=True)
    item_name = models.CharField(max_length=200, blank=True, null=True)
    item_description = models.CharField(max_length=300, blank=True, null=True)   # size / brand / specification
    qty = models.FloatField(default=0, blank=True)
    item_uom_id = models.ForeignKey(item_uom, null=True, blank=True, related_name='item_uom_id2quotationdtl', on_delete=models.DO_NOTHING, db_index=True)
    sales_rate = models.FloatField(default=0, blank=True)
    purchase_rate = models.FloatField(default=0, blank=True)     # shudhu reference, print e jay na
    item_w_dis = models.FloatField(default=0, blank=True)        # ei line er discount (Tk.)
    gross_dis = models.FloatField(default=0, blank=True)         # header discount er ei line er bhag
    gross_vat_tax = models.FloatField(default=0, blank=True)     # header VAT er ei line er bhag
    line_total = models.FloatField(default=0, blank=True)        # qty * rate - item_w_dis

    # audit fields
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2quotationdtl', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(editable=False, null=True, blank=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1777770000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2quotationdtl', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=1888880000000, editable=False)

    class Meta:
        ordering = ['sl_no', 'quotationdtl_id']
        indexes = [
            models.Index(fields=['quotation_id', 'item_id', 'item_uom_id'], name='quotationdtl_qt_item_uom_idx'),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            add_audit_update_fields(quotationDtls, self, kwargs)
            return super().save(*args, **kwargs)

        self.ss_created_on = timezone.now()
        # Detail er date sob somoy header er date er soman
        if self.quotation_id_id:
            self.quotation_date = self.quotation_id.quotation_date

        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                with transaction.atomic():
                    # Autoincrement ID and session fields
                    last = quotationDtls.objects.aggregate(
                        pk_no=Max('quotationdtl_id'),
                        created=Max('ss_created_session'),
                        modified=Max('ss_modified_session'),
                    )
                    self.quotationdtl_id = (last['pk_no'] or 1666660000000) + 1
                    self.ss_created_session = (last['created'] or 1777770000000) + 1
                    self.ss_modified_session = (last['modified'] or 1888880000000) + 1

                    super().save(*args, **kwargs)
                return
            except IntegrityError:
                if attempt == max_attempts - 1:
                    raise

    def __str__(self):
        return str(self.quotationdtl_id)


# quotationTerms table: user nijer moto Terms & Conditions setup kore rakhbe.
# branch_id khali = organization er shob branch e dekhabe.
# is_default = notun quotation khulle auto boshbe (branch er default age, na thakle org er default).
class quotationTerms(models.Model):
    terms_id = models.BigAutoField(primary_key=True)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2quotationterms', on_delete=models.DO_NOTHING, db_index=True)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2quotationterms', on_delete=models.DO_NOTHING, db_index=True)
    title = models.CharField(max_length=100)
    terms_text = models.TextField(blank=True, default='')
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    # audit fields
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2quotationterms', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2quotationterms', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_default', 'title', 'terms_id']

    def __str__(self):
        return self.title
