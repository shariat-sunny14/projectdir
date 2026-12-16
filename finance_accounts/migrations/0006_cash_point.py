from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('finance_accounts', '0005_menu_groups'),
    ]
    operations = [
        migrations.AddField(model_name='cashsession', name='cash_point_id', field=models.BigIntegerField(blank=True, db_index=True, null=True)),
        migrations.CreateModel(
            name='CashPoint',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('org_id', models.BigIntegerField(db_index=True)),
                ('branch_id', models.BigIntegerField(db_index=True)),
                ('code', models.CharField(blank=True, default='', max_length=20)),
                ('name', models.CharField(max_length=80)),
                ('store_id', models.BigIntegerField(blank=True, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_on', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'db_table': 'fa_cash_point', 'ordering': ('branch_id', 'name'), 'unique_together': {('branch_id', 'name')}},
        ),
        migrations.CreateModel(
            name='CashPointAccess',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('is_default', models.BooleanField(default=False)),
                ('cash_point', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='access', to='finance_accounts.cashpoint')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='fa_cash_points', to=settings.AUTH_USER_MODEL)),
            ],
            options={'db_table': 'fa_cash_point_access', 'unique_together': {('cash_point', 'user')}},
        ),
    ]
