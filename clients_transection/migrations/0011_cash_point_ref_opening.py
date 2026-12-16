from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('clients_transection', '0010_cash_point_ref'),
    ]
    operations = [
        migrations.AddField(model_name='opening_balance', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
