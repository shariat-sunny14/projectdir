# Deposit at Main Branch -> received at the main branch: the two rows point to each other through received_ref.
# Sub branch deposits dated before today are marked as settled (received_ref = -1), so only new ones wait in the "to receive" list.
from django.db import migrations, models
from django.utils import timezone


def settle_old(apps, schema_editor):
    S = apps.get_model('bank_statement', 'daily_bank_statement')
    S.objects.filter(is_branch_deposit=True, received_ref__isnull=True, deposit_date__lt=timezone.localdate()).update(received_ref=-1)


class Migration(migrations.Migration):

    dependencies = [
        ('bank_statement', '0008_cash_on_hands_datewise'),
    ]

    operations = [
        migrations.AddField(
            model_name='daily_bank_statement',
            name='received_ref',
            field=models.BigIntegerField(blank=True, db_index=True, null=True),
        ),
        migrations.RunPython(settle_old, migrations.RunPython.noop),
    ]
