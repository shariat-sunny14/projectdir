from django.db import models
from module_setup.models import feature_list, module_list, module_type
from django.contrib.auth import get_user_model
User = get_user_model()

# ---------------------------------------------------------------------------
# feature_documentation
# Stores the AI Software Trainer content (Title, Description, Purpose,
# Who Can Use, Navigation, Steps, Required Fields, Validation Rules,
# Permissions, Common Mistakes, Troubleshooting, Tips, FAQ, Important
# Notes). Linked back to module_list / module_type / feature_list so a
# document always belongs to a specific feature in the ERP.
# ---------------------------------------------------------------------------
class feature_documentation(models.Model):
    feature_doc_id = models.BigAutoField(
        primary_key=True, default=12000000001, editable=False)

    module_id = models.ForeignKey(
        module_list, null=True, blank=True,
        related_name='module_id2feature_doc', on_delete=models.DO_NOTHING)
    type_id = models.ForeignKey(
        module_type, null=True, blank=True,
        related_name='type_id2feature_doc', on_delete=models.DO_NOTHING)
    feature_id = models.ForeignKey(
        feature_list, null=True, blank=True,
        related_name='feature_id2feature_doc', on_delete=models.DO_NOTHING)

    title = models.CharField(max_length=200, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    purpose = models.TextField(null=True, blank=True)
    who_can_use = models.TextField(
        null=True, blank=True,
        help_text="Comma separated roles, e.g. Reception, Doctor, Admin, Cashier, Lab User")
    steps = models.TextField(
        null=True, blank=True,
        help_text="One instruction per line, e.g. Step 1: Open Patient Registration")
    important_notes = models.TextField(null=True, blank=True)

    navigation = models.TextField(
        null=True, blank=True,
        help_text="Menu path, e.g. Main Menu > Patient Management > Patient Registration")
    required_fields = models.TextField(
        null=True, blank=True, help_text="One field per line")
    validation_rules = models.TextField(null=True, blank=True)
    permissions = models.TextField(
        null=True, blank=True,
        help_text="Who can Create / Update / Delete / Approve / Print / Export")
    common_mistakes = models.TextField(null=True, blank=True)
    troubleshooting = models.TextField(null=True, blank=True)
    tips = models.TextField(null=True, blank=True)
    faq = models.TextField(
        null=True, blank=True, help_text="Format: Q: ... / A: ... per line")

    screenshot = models.ImageField(
        upload_to='feature_doc/screenshots/', null=True, blank=True)
    video_link = models.URLField(max_length=300, null=True, blank=True)

    is_active = models.BooleanField(default=True)

    ss_creator = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_creator2feature_documentation',
        on_delete=models.DO_NOTHING, editable=False)
    ss_created_on = models.DateTimeField(auto_now_add=True)
    ss_created_session = models.BigIntegerField(
        null=True, blank=True, default=1200000000000, editable=False)
    ss_modifier = models.ForeignKey(
        User, null=True, blank=True, related_name='ss_modifier2feature_documentation',
        on_delete=models.DO_NOTHING)
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.BigIntegerField(
        null=True, blank=True, default=120100000000, editable=False)

    class Meta:
        ordering = ['-ss_created_on']

    def save(self, *args, **kwargs):
        doc_data = feature_documentation.objects.all()

        if doc_data.exists() and self._state.adding:
            last_order = doc_data.latest('feature_doc_id')
            user_session = doc_data.latest('ss_created_session')
            modifier_session = doc_data.latest('ss_modified_session')
            self.feature_doc_id = int(last_order.feature_doc_id) + 1
            self.ss_created_session = int(user_session.ss_created_session) + 1
            self.ss_modified_session = int(
                modifier_session.ss_modified_session) + 1
        super().save(*args, **kwargs)

    def steps_as_list(self):
        if not self.steps:
            return []
        return [line.strip() for line in self.steps.splitlines() if line.strip()]

    def who_can_use_as_list(self):
        if not self.who_can_use:
            return []
        return [role.strip() for role in self.who_can_use.split(',') if role.strip()]

    def required_fields_as_list(self):
        if not self.required_fields:
            return []
        return [line.strip() for line in self.required_fields.splitlines() if line.strip()]

    def is_complete(self):
        required = [self.title, self.description, self.purpose, self.steps]
        return all(bool(field) for field in required)

    def __str__(self):
        return self.title or str(self.feature_doc_id)
