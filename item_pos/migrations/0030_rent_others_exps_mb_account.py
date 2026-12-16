# Others Expense: the mobile banking account (Banks Setup > Mobile Banking) a Bkash / Nagad / Upay / UCash expense was paid from.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0003_mobile_bank_accounts'),
        ('item_pos', '0029_payment_list_pay_account'),
    ]

    operations = [
        migrations.AddField(
            model_name='rent_others_exps',
            name='mb_account_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='mb_account2other_exps', to='bank_setup.mobile_bank_accounts'),
        ),
    ]
