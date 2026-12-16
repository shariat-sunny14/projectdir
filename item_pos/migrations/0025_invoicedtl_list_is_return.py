from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('item_pos', '0024_invoice_list_uniq_inv_no'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoicedtl_list',
            name='is_return',
            field=models.BooleanField(db_index=True, default=False),
        ),
    ]
