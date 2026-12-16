"""Billing Service > Payment Correction: the change log table, and the page in the menu (module Billing, group Billing Service),
given to superusers and added to the packages in use. Then rebuilds the side menu."""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

LINK = '/payment_correction/'


def add_menu(apps, schema_editor):
    try:
        from module_setup.models import module_type, feature_list
    except ImportError:
        return
    t = module_type.objects.filter(type_name='Billing Service').select_related('module_id').first() or module_type.objects.filter(type_code='INVSSR').first()
    if not t:
        print('Billing Service menu group not found: add Payment Correction (%s) in Module Setup.' % LINK)
        return
    f = feature_list.objects.filter(feature_page_link=LINK).first()
    if not f:
        f = feature_list(feature_no='PAYCOR-01', feature_name='Payment Correction', feature_type='Form', serial_no=15, feature_code='PAYCORRECT',
                         feature_page_link=LINK, command_name='Payment Correction', module_id=t.module_id, type_id=t, feature_icon='bx bx-transfer-alt',
                         is_active=True)
        f.save()
    try:
        from finance_accounts import menu
        from django.contrib.auth import get_user_model
        menu.add_to_packages([f])
        menu.grant(get_user_model().objects.filter(is_active=True, is_superuser=True), [f])
        menu.rebuild_nav()
    except Exception as e:  # menu files are a cache; never fail the migration over them
        print('side menu not rebuilt (%s). Save anything in User Setup > Access to rebuild it.' % e)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('finance_accounts', '0011_cash_point_store_default'),
    ]

    operations = [
        migrations.CreateModel(
            name='PaymentCorrection',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('org_id', models.BigIntegerField(db_index=True)),
                ('branch_id', models.BigIntegerField(db_index=True)),
                ('pay_id', models.BigIntegerField(db_index=True)),
                ('inv_id', models.BigIntegerField(blank=True, null=True)),
                ('inv_no', models.CharField(blank=True, default='', max_length=30)),
                ('pay_date', models.DateField(db_index=True)),
                ('collection_mode', models.CharField(blank=True, default='', max_length=10)),
                ('old_pay_mode', models.CharField(blank=True, default='', max_length=10)),
                ('new_pay_mode', models.CharField(blank=True, default='', max_length=10)),
                ('old_pay_amt', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ('new_pay_amt', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ('old_cashout_charge', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ('new_cashout_charge', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ('old_detail', models.JSONField(blank=True, default=dict)),
                ('new_detail', models.JSONField(blank=True, default=dict)),
                ('cash_change', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ('reason', models.CharField(max_length=250)),
                ('changed_on', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('changed_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'fa_payment_correction',
                'ordering': ['-changed_on', '-id'],
            },
        ),
        migrations.RunPython(add_menu, migrations.RunPython.noop),
    ]
