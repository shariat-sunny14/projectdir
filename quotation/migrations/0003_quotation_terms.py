from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("organizations", "0017_branchslist_allow_negative_stock"),
        ("quotation", "0002_quotation_menu"),
    ]

    operations = [
        migrations.CreateModel(
            name="quotationTerms",
            fields=[
                ("terms_id", models.BigAutoField(primary_key=True, serialize=False)),
                ("title", models.CharField(max_length=100)),
                ("terms_text", models.TextField(blank=True, default="")),
                ("is_default", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("ss_created_on", models.DateTimeField(auto_now_add=True, null=True, blank=True)),
                ("ss_modified_on", models.DateTimeField(auto_now=True)),
                ("branch_id", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name="branch_id2quotationterms", to="organizations.branchslist")),
                ("org_id", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name="org_id2quotationterms", to="organizations.organizationlst")),
                ("ss_creator", models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name="ss_creator2quotationterms", to=settings.AUTH_USER_MODEL)),
                ("ss_modifier", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name="ss_modifier2quotationterms", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-is_default", "title", "terms_id"]},
        ),
    ]
