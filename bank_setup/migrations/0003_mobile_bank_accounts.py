# Banks Setup > Mobile Banking: bKash / Nagad / Upay / uCash accounts per org (optionally per branch).
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('organizations', '0001_initial'),
        ('bank_setup', '0002_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='mobile_bank_accounts',
            fields=[
                ('mb_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('provider', models.CharField(choices=[('5', 'Bkash'), ('6', 'Nagad'), ('7', 'Upay'), ('8', 'UCash')], db_index=True, max_length=4)),
                ('account_name', models.CharField(max_length=150)),
                ('account_no', models.CharField(max_length=30)),
                ('account_type', models.CharField(blank=True, choices=[('Personal', 'Personal'), ('Agent', 'Agent'), ('Merchant', 'Merchant')], default='Merchant', max_length=20)),
                ('remarks', models.CharField(blank=True, max_length=150, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('branch_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='branch_id2mobilebanks', to='organizations.branchslist')),
                ('org_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org_id2mobilebanks', to='organizations.organizationlst')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2mobilebanks', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2mobilebanks', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'indexes': [models.Index(fields=['org_id', 'provider', 'is_active'], name='mb_org_provider_active_idx')],
            },
        ),
    ]
