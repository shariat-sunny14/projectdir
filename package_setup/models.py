from django.db import models
from decimal import Decimal, InvalidOperation
from bill_templates.models import in_apps_templates
from module_setup.models import feature_list
from organizations.models import organizationlst
from django.contrib.auth import get_user_model
User = get_user_model()


# Create your models here.

# ---------------- Package List ----------------
class package_list(models.Model):
    package_id = models.BigAutoField(
        primary_key=True, default=12000000001, editable=False)
    package_no = models.CharField(max_length=50, null=True, blank=True)
    package_name = models.CharField(max_length=150, null=True, blank=True)
    package_code = models.CharField(max_length=50, null=True, blank=True)
    package_description = models.TextField(null=True, blank=True)

    package_img = models.ImageField(upload_to='package_img', max_length=255, null=True, blank=True)

    installation_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    installation_discount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    installation_discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    service_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    service_discount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    service_discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    is_board = models.BooleanField(default=False)
    is_pharmacy = models.BooleanField(default=False)
    is_grocery = models.BooleanField(default=False)
    is_sanitary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=False)
    ss_creator = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_creator2package_list', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(
        null=True, blank=True, default=1200000000000, editable=False)
    ss_modifier = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_modifier2package_list', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(
        null=True, blank=True, default=120100000000, editable=False)

    # ---------------- Calculation helpers ----------------
    def _calculate_fee_block(self, fee, discount, discount_percentage):
        """
        fee, discount, discount_percentage - এই তিনটার মধ্যে consistency
        বজায় রেখে (discount, discount_percentage) return করে।

        Rule:
        - percentage দেয়া থাকলে -> discount = fee * percentage / 100 (percentage priority)
        - percentage না দিয়ে শুধু discount দেয়া থাকলে -> percentage = discount / fee * 100
        - fee না থাকলে বা 0 হলে কোনো calculation হবে না, দেয়া value গুলাই থাকবে
        """
        if fee is None or fee == 0:
            return discount, discount_percentage

        try:
            fee = Decimal(fee)

            if discount_percentage not in (None, ''):
                discount_percentage = Decimal(discount_percentage)
                discount = (fee * discount_percentage / Decimal('100')).quantize(Decimal('0.01'))
            elif discount not in (None, ''):
                discount = Decimal(discount)
                discount_percentage = (discount / fee * Decimal('100')).quantize(Decimal('0.01'))
        except (InvalidOperation, TypeError):
            pass

        return discount, discount_percentage

    # ---------------- Net fee properties ----------------
    @property
    def net_installation_fee(self):
        try:
            fee = Decimal(self.installation_fee or 0)
            discount = Decimal(self.installation_discount or 0)
            return fee - discount
        except (InvalidOperation, TypeError):
            return Decimal('0.00')

    @property
    def net_service_fee(self):
        try:
            fee = Decimal(self.service_fee or 0)
            discount = Decimal(self.service_discount or 0)
            return fee - discount
        except (InvalidOperation, TypeError):
            return Decimal('0.00')

    @property
    def net_total_fee(self):
        return (self.net_installation_fee or Decimal('0')) + (self.net_service_fee or Decimal('0'))

    def save(self, *args, **kwargs):
        # --- installation fee/discount/percentage calculation ---
        self.installation_discount, self.installation_discount_percentage = self._calculate_fee_block(
            self.installation_fee, self.installation_discount, self.installation_discount_percentage
        )

        # --- service fee/discount/percentage calculation ---
        self.service_discount, self.service_discount_percentage = self._calculate_fee_block(
            self.service_fee, self.service_discount, self.service_discount_percentage
        )

        package_list_data = package_list.objects.all()

        if package_list_data.exists() and self._state.adding:
            last_order = package_list_data.latest('package_id')
            user_session = package_list_data.latest('ss_created_session')
            modifier_session = package_list_data.latest('ss_modified_session')
            self.package_id = int(last_order.package_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(
                modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.package_name)


# ---------------- Package <-> Feature mapping ----------------
class package_feature(models.Model):
    package_feature_id = models.BigAutoField(
        primary_key=True, default=12100000001, editable=False)
    package_id = models.ForeignKey(package_list, null=True, blank=True,
                                    related_name='package_id2package_feature', on_delete=models.CASCADE)
    feature_id = models.ForeignKey(feature_list, null=True, blank=True,
                                    related_name='feature_id2package_feature', on_delete=models.DO_NOTHING)
    is_active = models.BooleanField(default=True)
    ss_creator = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_creator2package_feature', on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(
        null=True, blank=True, default=1210000000000, editable=False)
    ss_modifier = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_modifier2package_feature', on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(
        null=True, blank=True, default=121100000000, editable=False)

    class Meta:
        unique_together = ('package_id', 'feature_id')

    def save(self, *args, **kwargs):
        package_feature_data = package_feature.objects.all()

        if package_feature_data.exists() and self._state.adding:
            last_order = package_feature_data.latest('package_feature_id')
            user_session = package_feature_data.latest('ss_created_session')
            modifier_session = package_feature_data.latest('ss_modified_session')
            self.package_feature_id = int(last_order.package_feature_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(
                modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.package_id} - {self.feature_id}"


# ---------------- Template path mapping per store type ----------------
# package_list er is_board / is_pharmacy / is_grocery / is_sanitary flag onujayi
# in_apps_templates er field gula ki hobe, seta ei dict e define kora holo.
STORE_TEMPLATE_MAP = {
    'is_board': {
        'billing_temp': 'board_store',
        'inv_can_temp': 'board_store/invoice_cancel',
        'item_can_temp': 'board_store/item_wise_invoice_cancel',
        'refund_coll_temp': 'board_store/refund_collection',
        'due_coll_temp': 'board_store/due_collections',
    },
    'is_pharmacy': {
        'billing_temp': 'pharmacy_store',
        'inv_can_temp': 'pharmacy_store/invoice_cancel',
        'item_can_temp': 'pharmacy_store/item_wise_invoice_cancel',
        'refund_coll_temp': 'pharmacy_store/refund_collection',
        'due_coll_temp': 'pharmacy_store/due_collections',
    },
    'is_grocery': {
        'billing_temp': 'grocery_store',
        'inv_can_temp': 'grocery_store/invoice_cancel',
        'item_can_temp': 'grocery_store/item_wise_invoice_cancel',
        'refund_coll_temp': 'grocery_store/refund_collection',
        'due_coll_temp': 'grocery_store/due_collections',
    },
    'is_sanitary': {
        'billing_temp': 'sanitary_store',
        'inv_can_temp': 'sanitary_store/invoice_cancel',
        'item_can_temp': 'sanitary_store/item_wise_invoice_cancel',
        'refund_coll_temp': 'sanitary_store/refund_collection',
        'due_coll_temp': 'sanitary_store/due_collections',
    },
}


# ---------------- Organization <-> Package mapping ----------------
class organization_package(models.Model):
    org_package_id = models.BigAutoField(
        primary_key=True, default=13000000001, editable=False)

    org = models.ForeignKey(
        organizationlst, null=True, blank=True,
        related_name='org2package', on_delete=models.DO_NOTHING)

    package = models.ForeignKey(
        package_list, null=True, blank=True,
        related_name='package2org', on_delete=models.DO_NOTHING)

    is_active = models.BooleanField(default=False)  # eituku diye bujha jabe ei muhurte org ta ei package ta use korche kina

    ss_creator = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_creator2org_package',
        on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(
        null=True, blank=True, default=1300000000000, editable=False)

    ss_modifier = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_modifier2org_package',
        on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(
        null=True, blank=True, default=140000000000, editable=False)

    def save(self, *args, **kwargs):
        org_package_data = organization_package.objects.all()

        if org_package_data.exists() and self._state.adding:
            last_order = org_package_data.latest('org_package_id')
            user_session = org_package_data.latest('ss_created_session')
            modifier_session = org_package_data.latest('ss_modified_session')
            self.org_package_id = int(last_order.org_package_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(
                modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

        # package select kora hoye gele, oi package er store-type flag onujayi
        # org er jonno in_apps_templates entry create/update kora hocche.
        self.sync_in_apps_templates()

    def sync_in_apps_templates(self):

        if not self.package or not self.org:
            return

        template_values = None
        for flag_name, values in STORE_TEMPLATE_MAP.items():
            if getattr(self.package, flag_name, False):
                template_values = values
                break

        if not template_values:
            return

        in_apps_templates.objects.update_or_create(
            org_id=self.org,
            defaults={
                'billing_temp': template_values['billing_temp'],
                'inv_can_temp': template_values['inv_can_temp'],
                'item_can_temp': template_values['item_can_temp'],
                'refund_coll_temp': template_values['refund_coll_temp'],
                'due_coll_temp': template_values['due_coll_temp'],
                'ss_creator': self.ss_modifier,
                'ss_modifier': self.ss_modifier,
            }
        )

    def __str__(self):
        return f"{self.org} - {self.package}"

    class Meta:
        unique_together = ('org', 'package', 'is_active')

# ---------------- Organization package change log ----------------
# Organization Package Manager page theke je kono assign / change /
# activate / deactivate korle ekhane ekta row pore — ke, kokhon, ki korlo.
class organization_package_log(models.Model):
    ACTION_CHOICES = (
        ('assign', 'Assign'),
        ('change', 'Change'),
        ('activate', 'Activate'),
        ('deactivate', 'Deactivate'),
    )

    log_id = models.BigAutoField(primary_key=True)
    org = models.ForeignKey(
        organizationlst, null=True, blank=True,
        related_name='org2package_log', on_delete=models.DO_NOTHING)
    old_package = models.ForeignKey(
        package_list, null=True, blank=True,
        related_name='old_package2org_log', on_delete=models.DO_NOTHING)
    new_package = models.ForeignKey(
        package_list, null=True, blank=True,
        related_name='new_package2org_log', on_delete=models.DO_NOTHING)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    note = models.CharField(max_length=255, null=True, blank=True)
    ss_creator = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_creator2org_package_log',
        on_delete=models.DO_NOTHING)
    ss_created_on = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-ss_created_on', '-log_id')

    def __str__(self):
        return f"{self.org} - {self.action} - {self.new_package or self.old_package}"
