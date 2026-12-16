from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('finance_accounts', '0010_cash_point_forms'),
    ]
    operations = [
        migrations.AddField(model_name='cashpointstore', name='is_default', field=models.BooleanField(default=False)),
    ]
