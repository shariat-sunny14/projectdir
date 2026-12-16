# Loan: the bank / mobile banking account (Banks Setup) of a disbursement / repayment.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0003_mobile_bank_accounts'),
        ('loan_management', '0005_cash_point_ref'),
    ]

    operations = [
        migrations.AddField(
            model_name='loantransaction',
            name='bank_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='bank_id2loan', to='bank_setup.bank_lists'),
        ),
        migrations.AddField(
            model_name='loantransaction',
            name='mb_account_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='mb_account2loan', to='bank_setup.mobile_bank_accounts'),
        ),
    ]
