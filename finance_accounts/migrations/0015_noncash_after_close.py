# Accounts > Settings: "Non-cash after Day Close". When on, an admin (is_staff / superuser) may save collections and
# payments paid fully by a non-cash pay mode after the branch's Day Close. Adds one column to fa_settings (default off).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('finance_accounts', '0014_daybook_review'),
    ]

    operations = [
        migrations.AddField(
            model_name='accountsettings',
            name='noncash_after_close',
            field=models.BooleanField(default=False),
        ),
    ]
