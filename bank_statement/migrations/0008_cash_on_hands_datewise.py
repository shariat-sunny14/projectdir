# cash_on_hands becomes date-wise: one row per org + branch + cash_date.
# Each row now holds the NET cash movement of that date; the balance on a date is the SUM of all rows up to it.
#
# Old data: every org/branch had one row holding the running balance. That balance is kept as an
# "opening balance" row dated the day before this migration runs, so the current balance does not change.
# If an org/branch had more than one old row they are added together into one row.
from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone


def to_datewise(apps, schema_editor):
    CashOnHands = apps.get_model('bank_statement', 'cash_on_hands')
    opening_date = timezone.localdate() - timedelta(days=1)
    groups = {}
    for row in CashOnHands.objects.filter(cash_date__isnull=True).order_by('on_cash_id'):
        groups.setdefault((row.org_id_id, row.branch_id_id), []).append(row)
    for rows in groups.values():
        keep = rows[0]
        keep.on_hand_cash = round(sum(float(r.on_hand_cash or 0) for r in rows), 2)
        keep.cash_date = opening_date
        keep.save(update_fields=['on_hand_cash', 'cash_date'])
        extra = [r.pk for r in rows[1:]]
        if extra:
            CashOnHands.objects.filter(pk__in=extra).delete()


def back_to_single(apps, schema_editor):
    """Reverse: fold every date row of an org/branch back into one balance row."""
    CashOnHands = apps.get_model('bank_statement', 'cash_on_hands')
    groups = {}
    for row in CashOnHands.objects.order_by('on_cash_id'):
        groups.setdefault((row.org_id_id, row.branch_id_id), []).append(row)
    for rows in groups.values():
        keep = rows[0]
        keep.on_hand_cash = round(sum(float(r.on_hand_cash or 0) for r in rows), 2)
        keep.save(update_fields=['on_hand_cash'])
        extra = [r.pk for r in rows[1:]]
        if extra:
            CashOnHands.objects.filter(pk__in=extra).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('bank_statement', '0007_cash_point_ref'),
    ]

    operations = [
        migrations.AddField(
            model_name='cash_on_hands',
            name='cash_date',
            field=models.DateField(null=True, blank=True, db_index=True),
        ),
        migrations.RunPython(to_datewise, back_to_single),
        migrations.AlterField(
            model_name='cash_on_hands',
            name='cash_date',
            field=models.DateField(default=timezone.localdate, db_index=True),
        ),
        migrations.AddConstraint(
            model_name='cash_on_hands',
            constraint=models.UniqueConstraint(fields=('org_id', 'branch_id', 'cash_date'), name='uniq_cash_on_hands_org_branch_date'),
        ),
    ]
