from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('loan_management', '0004_loantransaction_payment_branch_id'),
    ]
    operations = [
        migrations.AddField(model_name='loantransaction', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
