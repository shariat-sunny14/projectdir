# Branch Setup: "Allow Replica Mode" flag (default off).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0018_organizationlst_is_cash_review_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='branchslist',
            name='allow_replica_mode',
            field=models.BooleanField(default=False),
        ),
    ]
