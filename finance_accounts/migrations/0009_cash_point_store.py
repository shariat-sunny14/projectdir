from django.db import migrations, models
import django.db.models.deletion


def copy_store(apps, schema_editor):
    CP = apps.get_model('finance_accounts', 'CashPoint')
    CS = apps.get_model('finance_accounts', 'CashPointStore')
    for cp in CP.objects.filter(store_id__isnull=False):
        CS.objects.get_or_create(cash_point=cp, store_id=cp.store_id)


class Migration(migrations.Migration):
    dependencies = [
        ('finance_accounts', '0008_daybook_cash_point'),
    ]
    operations = [
        migrations.CreateModel(
            name='CashPointStore',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('store_id', models.BigIntegerField(db_index=True)),
                ('cash_point', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stores', to='finance_accounts.cashpoint')),
            ],
            options={'db_table': 'fa_cash_point_store', 'unique_together': {('cash_point', 'store_id')}},
        ),
        migrations.RunPython(copy_store, migrations.RunPython.noop),
    ]
