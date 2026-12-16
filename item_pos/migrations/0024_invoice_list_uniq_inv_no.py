from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('item_pos', '0023_backfill_invoice_inv_no'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='invoice_list',
            constraint=models.UniqueConstraint(fields=('inv_no',), name='uniq_invoice_list_inv_no'),
        ),
    ]
