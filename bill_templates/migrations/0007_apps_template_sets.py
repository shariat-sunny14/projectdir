from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('organizations', '0001_initial'),
        ('bill_templates', '0006_rename_btemp_name_in_apps_templates_billing_temp_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='in_apps_template_sets',
            fields=[
                ('set_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('set_name', models.CharField(max_length=100)),
                ('base_shop', models.CharField(blank=True, max_length=60, null=True)),
                ('billing_temp', models.CharField(blank=True, max_length=100, null=True)),
                ('inv_can_temp', models.CharField(blank=True, max_length=100, null=True)),
                ('item_can_temp', models.CharField(blank=True, max_length=100, null=True)),
                ('refund_coll_temp', models.CharField(blank=True, max_length=100, null=True)),
                ('due_coll_temp', models.CharField(blank=True, max_length=100, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('org_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org_id2apps_temp_sets', to='organizations.organizationlst')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2apps_temp_sets', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2apps_temp_sets', to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
