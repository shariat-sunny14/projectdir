from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('local_purchase_return', '0006_alter_lp_return_details_is_returned_and_more'),
    ]
    operations = [
        migrations.AddField(model_name='lp_return_details', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
