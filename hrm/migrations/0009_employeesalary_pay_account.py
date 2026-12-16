# Salary: the bank / mobile banking account (Banks Setup) the salary was paid from.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0003_mobile_bank_accounts'),
        ('hrm', '0008_cash_point_ref'),
    ]

    operations = [
        migrations.AddField(
            model_name='employeesalary',
            name='bank_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='bank_id2salary', to='bank_setup.bank_lists'),
        ),
        migrations.AddField(
            model_name='employeesalary',
            name='mb_account_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='mb_account2salary', to='bank_setup.mobile_bank_accounts'),
        ),
    ]
