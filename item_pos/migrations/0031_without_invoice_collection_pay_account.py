# Without Invoice Collection: the bank / mobile banking account (Banks Setup) each pay mode was collected into.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0003_mobile_bank_accounts'),
        ('item_pos', '0030_rent_others_exps_mb_account'),
    ]

    operations = [
        migrations.AddField(
            model_name='without_invoice_collection',
            name='bank_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='bank_id2wo_inv_coll', to='bank_setup.bank_lists'),
        ),
        migrations.AddField(
            model_name='without_invoice_collection',
            name='mb_account_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='mb_account2wo_inv_coll', to='bank_setup.mobile_bank_accounts'),
        ),
    ]
