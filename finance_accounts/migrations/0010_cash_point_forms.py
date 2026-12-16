from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('finance_accounts', '0009_cash_point_store'),
    ]
    operations = [
        migrations.AddField(model_name='cashpoint', name='forms', field=models.CharField(blank=True, default='', max_length=200)),
    ]
