from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('bank_statement', '0006_daily_bank_statement_main_branch_id_and_more'),
    ]
    operations = [
        migrations.AddField(model_name='daily_bank_statement', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
