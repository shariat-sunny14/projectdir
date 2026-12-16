from django.db import models
from G_R_N_with_without.models import without_GRN
from organizations.models import branchslist, organizationlst
from supplier_setup.models import suppliers
from store_setup.models import store
from item_setup.models import items
from django.contrib.auth import get_user_model
User = get_user_model()

# Create your models here.
class grn_return_details(models.Model):
    cash_point_ref = models.BigIntegerField(null=True, blank=True, editable=False, db_index=True)  # Accounts > Cash Points (fa_cash_point.id)
    grn_rtndtl_id = models.BigAutoField(primary_key=True, default=9988100000000, editable=False, db_index=True)
    wo_grn_id = models.ForeignKey(without_GRN, null=True, blank=True, related_name='wo_grn_id2grnrtndtl', on_delete=models.DO_NOTHING, editable=False, db_index=True)
    id_org = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2grnrtndtl', on_delete=models.DO_NOTHING, db_index=True)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2grnrtndtl', on_delete=models.DO_NOTHING, db_index=True)
    store_id = models.ForeignKey(store, null=True, blank=True, related_name='store_id2grnrtndtl', on_delete=models.DO_NOTHING, editable=False, db_index=True)
    item_id = models.ForeignKey(items, null=True, blank=True, related_name='item_id2grnrtndtl', on_delete=models.DO_NOTHING, editable=False, db_index=True)
    supplier_id = models.ForeignKey(suppliers, null=True, blank=True, related_name='supplier_id2grnrtndtl', on_delete=models.DO_NOTHING, db_index=True)
    return_qty = models.FloatField(null=True, blank=True)
    is_canceled = models.BooleanField(default=False)
    is_cancel_qty = models.FloatField(null=True, blank=True)
    is_returned = models.BooleanField(default=False, db_index=True)
    returned_date = models.CharField(max_length=150, null=True, blank=True, db_index=True)
    is_returned_by = models.ForeignKey(User, null=True, blank=True, related_name='user_id2grnrtndtl', on_delete=models.DO_NOTHING, db_index=True)
    unit_price = models.FloatField(null=True, blank=True)
    dis_percentage = models.FloatField(null=True, blank=True)
    item_batch = models.CharField(max_length=150, null=True, blank=True)
    item_exp_date = models.DateField(null=True, blank=True)
    returned_remarks = models.TextField(max_length=300, default="", blank=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2grnrtndtl', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True, db_index=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=5596700000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2grnrtndtl', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True, db_index=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=3337809000000, editable=False)

    class Meta:
        indexes = [
            models.Index(fields=['wo_grn_id', 'item_id', 'is_returned']),
            models.Index(fields=['store_id']),
        ]
    
    def save(self, *args, **kwargs):
        
        lpdtls_data = grn_return_details.objects.all()

        if lpdtls_data.exists() and self._state.adding:
            last_orderdtl = lpdtls_data.latest('grn_rtndtl_id')
            user_session = lpdtls_data.latest('ss_created_session')
            modifier_session = lpdtls_data.latest('ss_modified_session')
            self.grn_rtndtl_id = int(last_orderdtl.grn_rtndtl_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(modifier_session.ss_modified_session) + 1

        super().save(*args, **kwargs)


    def __str__(self):
        return str(self.grn_rtndtl_id)