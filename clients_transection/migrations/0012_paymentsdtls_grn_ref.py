from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('clients_transection', '0011_cash_point_ref_opening'),
    ]
    operations = [
        migrations.AddField(model_name='paymentsdtls', name='grn_ref', field=models.BigIntegerField(blank=True, db_index=True, null=True)),
    ]
