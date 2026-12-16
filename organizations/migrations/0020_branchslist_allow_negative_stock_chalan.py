# Branch Setup: "Allow Negative Stock Chalan" flag (default on = old behaviour, chalan may take stock minus).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0019_branchslist_allow_replica_mode'),
    ]

    operations = [
        migrations.AddField(
            model_name='branchslist',
            name='allow_negative_stock_chalan',
            field=models.BooleanField(default=True),
        ),
    ]
