import random
from django.db import models, transaction
from datetime import datetime
from django.utils import timezone
from django.contrib.auth.models import AbstractUser
from organizations.models import branchslist, organizationlst

# Create your models here.
class User(AbstractUser):
    user_id = models.BigAutoField(primary_key=True, default=123401000000, editable=False)
    username = models.CharField(max_length=200, unique=True)
    org_id = models.BigIntegerField(null=True, blank=True)
    branch_id = models.BigIntegerField(null=True, blank=True)
    first_name = models.CharField(max_length=100, null=True, blank=True)
    last_name = models.CharField(max_length=100, null=True, blank=True)
    email = models.EmailField(max_length=100, unique=True, null=True, blank=True)
    designation = models.CharField(max_length=100, null=True, blank=True)
    default_pagelink = models.CharField(max_length=100, null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    expiry_status = models.BooleanField(default=False)
    password = models.CharField(max_length=100)
    is_login_status = models.BooleanField(default=False)
    # App admin: every admin-only facility of the software (that used to need is_staff) now checks is_admin.
    # is_staff keeps only the "All branches" access (see every branch of the organization) and Django admin-site login.
    is_admin = models.BooleanField(default=False)
    # User Setup > "Due Bill Chalan Not Allow": True hole ei user due thaka invoice er chalan korte parbe
    # (Branch Setup e block thakleo, approval chara). Onno user der branch er niyom e atkabe.
    due_bill_chalan_not_allow = models.BooleanField(default=False)
    ss_creator = models.ForeignKey('self', null=True, blank=True, related_name='ss_creator2user', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, default=1010100000000, editable=False)
    ss_modifier = models.ForeignKey('self', null=True, blank=True, related_name='ss_modifier2user', on_delete=models.DO_NOTHING, editable=False)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, default=1110100000000, editable=False)
    phone_no = models.BigIntegerField(null=True, blank=True, unique=True)
    profile_img = models.ImageField(upload_to='user_profile', max_length=255, null=True, blank=True)

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = []

    def save(self, *args, **kwargs):
        user_data = User.objects.all()

        if user_data.exists() and self._state.adding:
            last_order = user_data.latest('user_id')
            user_session = user_data.latest('ss_created_session')
            modifier_session = user_data.latest('ss_modified_session')
            self.user_id = int(last_order.user_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.user_id)
    

# system shut down
class SystemShutdown(models.Model):
    sys_id = models.BigAutoField(primary_key=True)
    sys_shut_down_date = models.DateField(default=timezone.now, editable=False)
    sys_down_time_validity = models.DateTimeField()
    sys_validity = models.DateField(blank=True, null=True)
    is_sys_shut_down = models.BooleanField(default=False)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2sys_shutd', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2sys_shutd', on_delete=models.DO_NOTHING)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2sys_shutd', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2sys_shutd', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, editable=False)

    def save(self, *args, **kwargs):
        if self._state.adding:  # Only modify IDs if it's a new record
            # Fetch the latest record for incrementing IDs and sessions
            last_record = SystemShutdown.objects.order_by('-sys_id').first()

            if last_record:
                self.sys_id = last_record.sys_id + 1
                self.ss_created_session = (last_record.ss_created_session or 2234567000000) + 1
                self.ss_modified_session = (last_record.ss_modified_session or 1234673500000) + 1
            else:
                # Initialize with default values if no previous record exists
                self.sys_id = 334455560000
                self.ss_created_session = 2234567000000
                self.ss_modified_session = 1234673500000

        super().save(*args, **kwargs)

    def __str__(self):
        return f"System Shutdown ID: {self.sys_id}"
    

class isWebsiteActivator(models.Model):
    web_id = models.BigAutoField(primary_key=True)
    is_website = models.BooleanField(default=False)
    ss_creator = models.ForeignKey(User, null=True, blank=True, related_name='ss_creator2websiteact', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, editable=False)
    ss_modifier = models.ForeignKey(User, null=True, blank=True, related_name='ss_modifier2websiteact', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, editable=False)

    def save(self, *args, **kwargs):
        if self._state.adding:  # Only modify IDs if it's a new record
            # Fetch the latest record for incrementing IDs and sessions
            last_record = isWebsiteActivator.objects.order_by('-web_id').first()  # <-- fixed

            if last_record:
                self.web_id = last_record.web_id + 1
                self.ss_created_session = (last_record.ss_created_session or 6666666000000) + 1
                self.ss_modified_session = (last_record.ss_modified_session or 7777773500000) + 1
            else:
                # Initialize with default values if no previous record exists
                self.web_id = 555555560000
                self.ss_created_session = 6666666000000
                self.ss_modified_session = 7777773500000

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Website Activator ID: {self.web_id}"
    

class SignupOTP(models.Model):
    email = models.EmailField()
    otp_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def generate_otp():
        return str(random.randint(100000, 999999))

    def __str__(self):
        return f"{self.email} - {self.otp_code}"    

class PasswordResetOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    otp_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)

    def generate_otp():
        return str(random.randint(100000,999999))
    
    
class IsCustomerDataLoaded(models.Model):
    loaded_id = models.BigAutoField(primary_key=True)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2dataloaded', on_delete=models.DO_NOTHING)
    is_package_booked = models.BooleanField(default=False)
    is_load_supplier = models.BooleanField(default=False)
    is_supplier_skip = models.BooleanField(default=False)
    is_load_type = models.BooleanField(default=False)
    is_type_skip = models.BooleanField(default=False)
    is_load_uom = models.BooleanField(default=False)
    is_uom_skip = models.BooleanField(default=False)
    is_load_category = models.BooleanField(default=False)
    is_category_skip = models.BooleanField(default=False)
    is_load_items = models.BooleanField(default=False)
    is_items_skip = models.BooleanField(default=False)
    is_all_data_loaded = models.BooleanField(default=False)

    ss_creator = models.ForeignKey(
        User, null=True, blank=True,
        related_name='ss_creator2dataloaded',
        on_delete=models.DO_NOTHING, editable=False
    )
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(null=True, blank=True, editable=False)

    ss_modifier = models.ForeignKey(
        User, null=True, blank=True,
        related_name='ss_modifier2dataloaded',
        on_delete=models.DO_NOTHING
    )
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(null=True, blank=True, editable=False)

    def save(self, *args, **kwargs):
        is_new = self._state.adding

        with transaction.atomic():
            # select_for_update() locks the row so two concurrent saves
            # can't read the same "last" value and collide.
            last_record = (
                IsCustomerDataLoaded.objects
                .select_for_update()
                .order_by('-loaded_id')
                .first()
            )

            if is_new:
                self.ss_created_session = (
                    (last_record.ss_created_session + 1)
                    if last_record else 5556666000000
                )
                self.ss_modified_session = self.ss_created_session
            else:
                # Bug fix: modified_session now updates on every save,
                # not only on the first insert.
                self.ss_modified_session = (
                    (last_record.ss_modified_session + 1)
                    if last_record else 6667773500000
                )

            super().save(*args, **kwargs)

    def __str__(self):
        return f"Data Loaded ID: {self.loaded_id}"