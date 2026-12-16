# Stock ledger table + in_stock.org_id backfill.
# SAFE FOR LIVE DATA: this migration never changes any stock_qty.
#   1) creates the new empty table "stock_movement"
#   2) fills in_stock.org_id ONLY where it is empty (NULL), taken from the row's store (store.org_id)

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def backfill_in_stock_org(apps, schema_editor):
    in_stock = apps.get_model('stock_list', 'in_stock')
    store = apps.get_model('store_setup', 'store')
    filled = 0
    for st in store.objects.exclude(org_id__isnull=True).only('store_id', 'org_id'):
        filled += in_stock.objects.filter(store_id=st.store_id, org_id__isnull=True).update(org_id=st.org_id_id)
    left = in_stock.objects.filter(org_id__isnull=True).count()
    print(f"\n  in_stock org_id filled: {filled} row(s); still empty (no store / store has no org): {left}")


def noop(apps, schema_editor):
    pass  # reverse: org_id is left as it is


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('item_setup', '0005_items_is_discount_percentace_items_is_discount_tk'),
        ('organizations', '0013_branchslist_vat_tax_per'),
        ('store_setup', '0003_store_is_not_countable'),
        ('stock_list', '0007_in_stock_history_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='stock_movement',
            fields=[
                ('move_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('qty', models.DecimalField(decimal_places=4, default=0, max_digits=18)),
                ('source_type', models.CharField(max_length=30)),
                ('source_id', models.BigIntegerField(blank=True, null=True)),
                ('source_line', models.BigIntegerField(blank=True, null=True)),
                ('action', models.CharField(max_length=20)),
                ('balance_after', models.FloatField(blank=True, null=True)),
                ('remarks', models.CharField(blank=True, max_length=200, null=True)),
                ('created_on', models.DateTimeField(auto_now_add=True)),
                ('branch_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='branch_id2stock_movement', to='organizations.branchslist')),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='created_by2stock_movement', to=settings.AUTH_USER_MODEL)),
                ('item_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='item_id2stock_movement', to='item_setup.items')),
                ('org_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org_id2stock_movement', to='organizations.organizationlst')),
                ('store_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='store_id2stock_movement', to='store_setup.store')),
            ],
            options={'db_table': 'stock_movement'},
        ),
        migrations.AddIndex(
            model_name='stock_movement',
            index=models.Index(fields=['source_type', 'source_line', 'item_id', 'store_id'], name='stk_move_line_idx'),
        ),
        migrations.AddIndex(
            model_name='stock_movement',
            index=models.Index(fields=['item_id', 'store_id', 'created_on'], name='stk_move_item_idx'),
        ),
        migrations.AddIndex(
            model_name='stock_movement',
            index=models.Index(fields=['source_type', 'source_id'], name='stk_move_doc_idx'),
        ),
        migrations.RunPython(backfill_in_stock_org, noop),
    ]
