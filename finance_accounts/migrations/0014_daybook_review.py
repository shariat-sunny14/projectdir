# Cash Closing Review now also lists the closed days (Day Close), because with the one-step Day Close
# there is often no separate cash session to review. Adds 3 review columns to fa_day_book.
# Days closed more than 7 days before this migration are marked accepted automatically, so the
# review list does not start with the whole old history. Nothing else is changed.

from datetime import timedelta

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone


def accept_old_days(apps, schema_editor):
    DayBook = apps.get_model('finance_accounts', 'DayBook')
    cut = timezone.localdate() - timedelta(days=7)
    DayBook.objects.filter(status='CLOSED', date__lt=cut, reviewed_on__isnull=True).update(
        reviewed_on=timezone.now(), review_note='Accepted automatically (closed before day review started)')


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('finance_accounts', '0013_billing_cash_alert_access'),
    ]

    operations = [
        migrations.AddField(
            model_name='daybook',
            name='reviewed_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='daybook',
            name='reviewed_on',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='daybook',
            name='review_note',
            field=models.CharField(blank=True, default='', max_length=250),
        ),
        migrations.RunPython(accept_old_days, migrations.RunPython.noop),
    ]
