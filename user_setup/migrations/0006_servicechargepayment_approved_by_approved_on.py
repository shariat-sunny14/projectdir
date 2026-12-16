from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('user_setup', '0005_rename_transaction_details_servicechargepayment_payment_trans_id'),
    ]

    operations = [
        migrations.AddField(
            model_name='servicechargepayment',
            name='approved_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='approved_by2service', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='servicechargepayment',
            name='approved_on',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
