# Day Close > Cash Transfer (Shop to Home): cash taken home from the shop drawer, kept in daily_bank_statement with its own flag.
# Every old screen filters by is_bank_statement / is_branch_deposit / is_branch_deposit_receive, so these rows never show as a bank deposit.
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('bank_statement', '0009_daily_bank_statement_received_ref'),
    ]

    operations = [
        migrations.AddField(
            model_name='daily_bank_statement',
            name='is_home_transfer',
            field=models.BooleanField(db_index=True, default=False),
        ),
    ]
