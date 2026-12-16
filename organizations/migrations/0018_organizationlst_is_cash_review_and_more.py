# Organization Setup > Module Wise Notification Access Info: 2 new flags (default off, so
# nothing changes for any organization until it is ticked there).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0017_branchslist_allow_negative_stock'),
    ]

    operations = [
        migrations.AddField(
            model_name='organizationlst',
            name='is_cash_review',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='organizationlst',
            name='is_noncash_verify',
            field=models.BooleanField(default=False),
        ),
    ]
