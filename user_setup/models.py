from django.db import models
from datetime import datetime
from django.utils import timezone
from module_setup.models import module_list, module_type, feature_list
from organizations.models import branchslist, organizationlst
from store_setup.models import store
from django.contrib.auth import get_user_model
User = get_user_model()


class access_list(models.Model):
    access_id = models.BigAutoField(primary_key=True, default=20000000001, editable=False)
    user_id = models.ForeignKey(User, null=True, blank=True, related_name='user_id2access_list', on_delete=models.DO_NOTHING, editable=False)
    feature_id = models.ForeignKey(feature_list, null=True, blank=True, related_name='feature_id2access_list', on_delete=models.DO_NOTHING, editable=False)
    is_active = models.BooleanField(default=False)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2access_list', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField( null=True, blank=True, default=2000000000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2access_list', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=101110000000, editable=False)

    def save(self, *args, **kwargs):
        access_data = access_list.objects.all()

        if access_data.exists() and self._state.adding:
            last_order = access_data.latest('access_id')
            user_session = access_data.latest('ss_created_session')
            modifier_session = access_data.latest('ss_modified_session')
            self.access_id = int(last_order.access_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(
                modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.access_id)


class store_access(models.Model):
    store_acc_id = models.BigAutoField(primary_key=True, default=133300000001, editable=False)
    user_id = models.ForeignKey(User, null=True, blank=True, related_name='user_id2store_access', on_delete=models.DO_NOTHING, editable=False)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2store_access', on_delete=models.DO_NOTHING)
    store_id = models.ForeignKey(store, null=True, blank=True, related_name='store_id2store_access', on_delete=models.DO_NOTHING)
    is_default = models.BooleanField(default=False)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2store_access', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=2220000000000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2store_access', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=333110000000, editable=False)

    def save(self, *args, **kwargs):
        access_data = store_access.objects.all()

        if access_data.exists() and self._state.adding:
            last_order = access_data.latest('store_acc_id')
            user_session = access_data.latest('ss_created_session')
            modifier_session = access_data.latest('ss_modified_session')
            self.store_acc_id = int(last_order.store_acc_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.store_acc_id)



class lookup_values(models.Model):
    lookup_id = models.BigAutoField(primary_key=True, default=1000000001, editable=False)
    identify_code = models.CharField(max_length=50, null=True, blank=True)
    name = models.CharField(max_length=150, null=True, blank=True)
    is_active = models.BooleanField(default=False)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2lookup_values', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1100100010000, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2lookup_values', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=1200200020000, editable=False)

    def save(self, *args, **kwargs):
        lookup_data = lookup_values.objects.all()

        if lookup_data.exists() and self._state.adding:
            last_order = lookup_data.latest('lookup_id')
            user_session = lookup_data.latest('ss_created_session')
            modifier_session = lookup_data.latest('ss_modified_session')
            self.lookup_id = int(last_order.lookup_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.lookup_id)
    

class serviceChargePayment(models.Model):
    service_id = models.BigAutoField(primary_key=True, default=1955500008000, editable=False)
    creater_date = models.DateField(default=timezone.now, editable=False)
    service_month = models.CharField(max_length=20, null=True, blank=True)
    service_year = models.CharField(max_length=30, null=True, blank=True)
    service_amt = models.IntegerField(null=True, blank=True)
    service_payment = models.IntegerField(null=True, blank=True)
    payment_trans_id = models.CharField(max_length=100, null=True, blank=True)
    reference = models.CharField(max_length=30, null=True, blank=True)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2service', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2service', on_delete=models.DO_NOTHING)
    is_passing = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(User, null=True, blank=True, related_name='approved_by2service', on_delete=models.DO_NOTHING)
    approved_on = models.DateTimeField(null=True, blank=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2service', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1672000000800, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2service', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=1789000000900, editable=False)

    def save(self, *args, **kwargs):
        last_data = serviceChargePayment.objects.all()

        if last_data.exists() and self._state.adding:
            last_order = last_data.latest('service_id')
            user_session = last_data.latest('ss_created_session')
            modifier_session = last_data.latest('ss_modified_session')
            self.service_id = int(last_order.service_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(
                modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.service_id)

# digital signature of a user (User Setup > signature button), printed on bill receipt / chalan
class user_signature(models.Model):
    sign_id = models.BigAutoField(primary_key=True)
    user_id = models.OneToOneField(User, related_name='user_id2signature', on_delete=models.CASCADE)
    sign_data = models.TextField(null=True, blank=True)   # PNG data-url
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2user_signature', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2user_signature', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)

    def __str__(self):
        return str(self.sign_id)
