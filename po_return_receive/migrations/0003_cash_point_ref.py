from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('po_return_receive', '0002_initial'),
    ]
    operations = [
        migrations.AddField(model_name='po_return_received_details', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
