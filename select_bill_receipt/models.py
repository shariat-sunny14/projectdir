from django.db import models
from organizations.models import organizationlst
from django.contrib.auth import get_user_model
User = get_user_model()

# Create your models here.
class in_bill_receipts(models.Model):
    receipt_id = models.BigAutoField(primary_key=True, default=100890000000, editable=False)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2receipts', on_delete=models.DO_NOTHING)
    receipt_name = models.CharField(max_length=100, null=True, blank=True)
    chalan_name = models.CharField(max_length=100, null=True, blank=True)
    # print template (page around the bill): "preset:<name>" or "custom:<layout_id>"
    receipt_layout = models.CharField(max_length=60, null=True, blank=True)
    chalan_layout = models.CharField(max_length=60, null=True, blank=True)
    # bill body design: 'old' (Old Receipt, the boxed bill) or 'new' (New Receipt, clean invoice)
    receipt_style = models.CharField(max_length=10, default='old', blank=True)
    # delivery chalan body design: 'old' (Old Chalan, the boxed chalan) or 'new' (New Chalan, clean look)
    chalan_style = models.CharField(max_length=10, default='old', blank=True)
    # letterhead (header) design for this company: a key of layouts.HEADER_STYLES,
    # '' = as the print template says.  Used on the bill receipt and the delivery chalan.
    header_design = models.CharField(max_length=20, default='', blank=True)
    # header colour for this company ('#rrggbb'), '' = the template's colour
    header_color = models.CharField(max_length=7, default='', blank=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2receipts', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1070300000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2receipts', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=106090000000, editable=False)

    def save(self, *args, **kwargs):
        receipt_data = in_bill_receipts.objects.all()

        if receipt_data.exists() and self._state.adding:
            last_order = receipt_data.latest('receipt_id')
            user_session = receipt_data.latest('ss_created_session')
            modifier_session = receipt_data.latest('ss_modified_session')
            self.receipt_id = int(last_order.receipt_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(modifier_session.ss_modified_session) + 1
            
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.receipt_id)


class in_receipt_layouts(models.Model):
    """A customised print template (copy of a ready-made one, or new)."""
    layout_id = models.BigAutoField(primary_key=True)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2receipt_layouts', on_delete=models.DO_NOTHING)
    layout_name = models.CharField(max_length=100)
    base_preset = models.CharField(max_length=60, null=True, blank=True)
    config = models.TextField(default='{}')  # JSON, see select_bill_receipt/layouts.py
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2receipt_layouts', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2receipt_layouts', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.layout_id} - {self.layout_name}'


class in_receipt_print_prefs(models.Model):
    """Each user's own choices in the bill / chalan print window (template, Old / New, Footer, font, signature), kept between prints."""
    pref_id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='receipt_print_prefs')
    doc = models.CharField(max_length=10)          # 'receipt' or 'chalan'
    footer = models.BooleanField(null=True, blank=True)   # None: as the template says
    # the user's own picks in the print window (None / empty: the org default)
    layout = models.CharField(max_length=60, null=True, blank=True)       # print template key: "preset:x" / "custom:1"
    style = models.CharField(max_length=10, null=True, blank=True)        # 'old' / 'new'
    font_size = models.PositiveSmallIntegerField(null=True, blank=True)   # % of the normal size (80 - 130)
    font_family = models.CharField(max_length=30, null=True, blank=True)  # key of FONTS in layouts.py
    sign_offset = models.SmallIntegerField(null=True, blank=True)         # mm: + up, - down (0 = page bottom)
    header = models.CharField(max_length=20, null=True, blank=True)       # header design key (None: the company's)
    header_color = models.CharField(max_length=7, null=True, blank=True)  # '#rrggbb' (None: the company's)
    ss_modified_on = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (('user', 'doc'),)

    def __str__(self):
        return f'{self.user_id} - {self.doc}'
