from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('item_pos', '0019_rent_others_exps_lookup_id'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoice_list',
            name='cash_point_ref',
            field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name='payment_list',
            name='cash_point_ref',
            field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True),
        ),
    ]
