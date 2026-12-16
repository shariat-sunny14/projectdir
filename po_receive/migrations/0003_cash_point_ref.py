from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('po_receive', '0002_initial'),
    ]
    operations = [
        migrations.AddField(model_name='po_receive_details', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
