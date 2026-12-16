from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('clients_transection', '0009_paymentsdtls_wo_grn_id'),
    ]
    operations = [
        migrations.AddField(model_name='paymentsdtls', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
