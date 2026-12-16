# Billing: the bank account (Cheque / Card / Bank Deposit) or mobile banking account (Bkash / Nagad / Upay / UCash)
# a payment was collected into. Old payments keep both empty (their bank_name text stays as it was).
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0003_mobile_bank_accounts'),
        ('item_pos', '0028_rent_others_exps_pay_mode'),
    ]

    operations = [
        migrations.AddField(
            model_name='payment_list',
            name='bank_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='bank_id2payment_list', to='bank_setup.bank_lists'),
        ),
        migrations.AddField(
            model_name='payment_list',
            name='mb_account_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='mb_account2payment_list', to='bank_setup.mobile_bank_accounts'),
        ),
    ]
