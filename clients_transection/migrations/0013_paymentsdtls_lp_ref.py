from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('clients_transection', '0012_paymentsdtls_grn_ref'),
    ]
    operations = [
        migrations.AddField(model_name='paymentsdtls', name='lp_ref', field=models.BigIntegerField(blank=True, db_index=True, null=True)),
    ]
