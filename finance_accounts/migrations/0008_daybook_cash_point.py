from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('finance_accounts', '0007_cash_point_menu'),
    ]
    operations = [
        migrations.AddField(model_name='daybook', name='cash_point_id', field=models.BigIntegerField(db_index=True, default=0)),
        migrations.AlterUniqueTogether(name='daybook', unique_together={('branch_id', 'cash_point_id', 'date')}),
    ]
