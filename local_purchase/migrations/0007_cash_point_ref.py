from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('local_purchase', '0006_alter_local_purchase_is_approved_and_more'),
    ]
    operations = [
        migrations.AddField(model_name='local_purchase', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
