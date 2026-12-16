from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('purchase_order', '0002_initial'),
    ]
    operations = [
        migrations.AddField(model_name='purchase_order_list', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
