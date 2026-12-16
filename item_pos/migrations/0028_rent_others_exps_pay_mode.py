# Others Expense: Pay Mode (Cash / Bkash / Nagad / Upay / UCash / Bank Deposit / Cheque / Card).
# Every old expense row was paid in cash, so all existing rows get pay_mode '1' (Cash) and every report keeps the
# same figures for old data.
from django.db import migrations, models
import django.db.models.deletion


def old_rows_cash(apps, schema_editor):
    rent_others_exps = apps.get_model('item_pos', 'rent_others_exps')
    rent_others_exps.objects.filter(models.Q(pay_mode__isnull=True) | models.Q(pay_mode='')).update(pay_mode='1')


class Migration(migrations.Migration):

    dependencies = [
        ('bank_setup', '0002_initial'),
        ('item_pos', '0027_pasting_tables'),
    ]

    operations = [
        migrations.AddField(
            model_name='rent_others_exps',
            name='pay_mode',
            field=models.CharField(blank=True, db_index=True, default='1', max_length=4),
        ),
        migrations.AddField(
            model_name='rent_others_exps',
            name='bank_id',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='bank_id2other_exps', to='bank_setup.bank_lists'),
        ),
        migrations.AddField(
            model_name='rent_others_exps',
            name='pay_mob_number',
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AddField(
            model_name='rent_others_exps',
            name='pay_reference',
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.RunPython(old_rows_cash, migrations.RunPython.noop),
    ]
