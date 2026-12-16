from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('credit_management', '0005_credit_transactions_descriptions'),
    ]
    operations = [
        migrations.AddField(model_name='credit_transactions', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
