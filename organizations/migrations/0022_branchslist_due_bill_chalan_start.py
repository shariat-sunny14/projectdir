# Branch Setup: "Due Bill Chalan Not Allow" works only for invoices from the day this migration runs.
# Every existing branch gets today's date; older invoices are never blocked, listed or notified.

from django.db import migrations, models
from django.utils import timezone


def set_start(apps, schema_editor):
    branchslist = apps.get_model('organizations', 'branchslist')
    branchslist.objects.filter(due_bill_chalan_start__isnull=True).update(due_bill_chalan_start=timezone.localdate())


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0021_branchslist_due_bill_chalan_not_allow'),
    ]

    operations = [
        migrations.AddField(
            model_name='branchslist',
            name='due_bill_chalan_start',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.RunPython(set_start, migrations.RunPython.noop),
    ]
