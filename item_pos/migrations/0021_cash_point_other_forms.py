from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('item_pos', '0020_cash_point_ref'),
    ]
    operations = [
        migrations.AddField(model_name='rent_others_exps', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
        migrations.AddField(model_name='carrying_cost_payments', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
        migrations.AddField(model_name='without_invoice_collection', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
