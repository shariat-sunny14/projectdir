from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('item_pos', '0025_invoicedtl_list_is_return'),
    ]

    operations = [
        migrations.AddField(
            model_name='payment_list',
            name='cashout_charge',
            field=models.FloatField(blank=True, default=0),
        ),
    ]
