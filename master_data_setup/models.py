from django.db import models
from django.contrib.auth import get_user_model
User = get_user_model()


class master_item_type(models.Model):
    master_type_id = models.BigAutoField(primary_key=True)
    type_no = models.CharField(max_length=50, null=True, blank=True)
    type_name = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2master_item_type', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2master_item_type', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.type_name or str(self.master_type_id)


class master_item_uom(models.Model):
    master_uom_id = models.BigAutoField(primary_key=True)
    item_uom_no = models.CharField(max_length=50, null=True, blank=True)
    item_uom_name = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2master_item_uom', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2master_item_uom', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.item_uom_name or str(self.master_uom_id)


class master_item_category(models.Model):
    master_category_id = models.BigAutoField(primary_key=True)
    category_no = models.CharField(max_length=50, null=True, blank=True)
    category_name = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2master_item_category', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2master_item_category', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.category_name or str(self.master_category_id)


class master_supplier(models.Model):
    master_supplier_id = models.BigAutoField(primary_key=True)
    supplier_no = models.CharField(max_length=100, null=True, blank=True)
    supplier_name = models.CharField(max_length=200, null=True, blank=True)
    company_name = models.CharField(max_length=200, null=True, blank=True)
    description = models.CharField(max_length=500, null=True, blank=True)
    address = models.CharField(max_length=500, null=True, blank=True)
    supplier_flag = models.IntegerField(null=True, blank=True, default=0)
    manufacturer_flag = models.IntegerField(null=True, blank=True, default=0)
    b2bclient_flag = models.IntegerField(null=True, blank=True, default=0)
    phone = models.BigIntegerField(null=True, blank=True)
    mobile = models.CharField(max_length=50, null=True, blank=True)
    supplier_email = models.EmailField(null=True, blank=True)
    supplier_fax = models.CharField(max_length=100, null=True, blank=True)
    supplier_web = models.CharField(max_length=100, null=True, blank=True)
    account_no = models.CharField(max_length=50, null=True, blank=True)
    supplier_remarks = models.CharField(max_length=500, null=True, blank=True)
    contact_person = models.CharField(max_length=100, null=True, blank=True)
    job_title = models.CharField(max_length=100, null=True, blank=True)
    con_per_phone = models.CharField(max_length=50, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2master_supplier', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2master_supplier', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.supplier_name or str(self.master_supplier_id)


class master_item(models.Model):
    master_item_id = models.BigAutoField(primary_key=True)
    item_no = models.CharField(max_length=100, null=True, blank=True)
    item_name = models.CharField(max_length=200, null=True, blank=True)
    type_id = models.ForeignKey(master_item_type, null=True, blank=True, related_name='master_type2master_item', on_delete=models.DO_NOTHING)
    item_uom_id = models.ForeignKey(master_item_uom, null=True, blank=True, related_name='master_uom2master_item', on_delete=models.DO_NOTHING)
    category_id = models.ForeignKey(master_item_category, null=True, blank=True, related_name='master_category2master_item', on_delete=models.DO_NOTHING)
    supplier_id = models.ForeignKey(master_supplier, null=True, blank=True, related_name='master_supplier2master_item', on_delete=models.DO_NOTHING)
    sales_price = models.CharField(max_length=100, null=True, blank=True)
    purchase_price = models.CharField(max_length=100, null=True, blank=True)
    box_qty = models.CharField(max_length=100, null=True, blank=True)
    re_order_qty = models.IntegerField(null=True, blank=True)
    discount_percentace = models.CharField(max_length=100, null=True, blank=True)
    discount_tk = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_foreign_flag = models.BooleanField(default=False)
    is_discount_able = models.BooleanField(default=False)
    is_expireable = models.BooleanField(default=False)
    is_discount_percentace = models.BooleanField(default=False)
    is_discount_tk = models.BooleanField(default=False)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2master_item', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2master_item', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.item_name or str(self.master_item_id)
    
class master_item_supplierdtl(models.Model):
    master_supplierdtl_id = models.BigAutoField(primary_key=True)
    item_id = models.ForeignKey(master_item, null=True, blank=True, related_name='master_item2master_supplierdtl', on_delete=models.DO_NOTHING)
    supplier_id = models.ForeignKey(master_supplier, null=True, blank=True, related_name='master_supplier2master_supplierdtl', on_delete=models.DO_NOTHING)
    quotation_price = models.CharField(max_length=100, null=True, blank=True)
    supp_sales_price = models.CharField(max_length=100, null=True, blank=True)
    supplier_is_active = models.BooleanField(default=True, null=True, blank=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2master_item_supplierdtl', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2master_item_supplierdtl', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('item_id', 'supplier_id')

    def __str__(self):
        return str(self.master_supplierdtl_id)