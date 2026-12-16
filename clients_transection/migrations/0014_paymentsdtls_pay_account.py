# Client / supplier payments: the bank / mobile banking account (Banks Setup) each pay mode was paid from.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0003_mobile_bank_accounts'),
        ('clients_transection', '0013_paymentsdtls_lp_ref'),
    ]

    operations = [
        migrations.AddField(
            model_name='paymentsdtls',
            name='bank_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='bank_id2paydtls', to='bank_setup.bank_lists'),
        ),
        migrations.AddField(
            model_name='paymentsdtls',
            name='mb_account_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='mb_account2paydtls', to='bank_setup.mobile_bank_accounts'),
        ),
    ]
