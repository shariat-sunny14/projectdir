from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('manual_return_receive', '0002_alter_manual_return_receive_is_approved_and_more'),
    ]
    operations = [
        migrations.AddField(model_name='manual_return_receive', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
