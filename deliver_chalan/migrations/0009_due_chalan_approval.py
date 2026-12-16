# Due Bill Chalan Approval table (one row per invoice an admin let through).

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('item_pos', '0028_rent_others_exps_pay_mode'),
        ('organizations', '0021_branchslist_due_bill_chalan_not_allow'),
        ('deliver_chalan', '0008_delivery_chalan_list_is_approved_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='due_chalan_approval',
            fields=[
                ('due_appr_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('is_approved', models.BooleanField(default=False)),
                ('due_amt', models.FloatField(blank=True, default=0)),
                ('remarks', models.CharField(blank=True, max_length=255, null=True)),
                ('approved_on', models.DateTimeField(blank=True, null=True)),
                ('is_requested', models.BooleanField(default=False)),
                ('requested_on', models.DateTimeField(blank=True, null=True)),
                ('requested_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='requested_by2due_chalan_appr', to=settings.AUTH_USER_MODEL)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('approved_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='approved_by2due_chalan_appr', to=settings.AUTH_USER_MODEL)),
                ('branch_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='branch_id2due_chalan_appr', to='organizations.branchslist')),
                ('inv_id', models.OneToOneField(on_delete=django.db.models.deletion.DO_NOTHING, related_name='inv_id2due_chalan_appr', to='item_pos.invoice_list')),
                ('org_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org_id2due_chalan_appr', to='organizations.organizationlst')),
                ('ss_creator', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2due_chalan_appr', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2due_chalan_appr', to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
