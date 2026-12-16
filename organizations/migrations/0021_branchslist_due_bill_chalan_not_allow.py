# Branch Setup: "Due Bill Chalan Not Allow" flag (default off = chalan as before).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0020_branchslist_allow_negative_stock_chalan'),
    ]

    operations = [
        migrations.AddField(
            model_name='branchslist',
            name='due_bill_chalan_not_allow',
            field=models.BooleanField(default=False),
        ),
    ]
