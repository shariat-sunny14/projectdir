# Pasting item (board): invoice level component list + delivery consumption

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('item_setup', '0007_item_pasting_map'),
        ('others_setup', '0001_initial'),
        ('store_setup', '0003_store_is_not_countable'),
        ('deliver_chalan', '0008_delivery_chalan_list_is_approved_and_more'),
        ('item_pos', '0026_payment_list_cashout_charge'),
    ]

    operations = [
        migrations.CreateModel(
            name='invoice_pasting_dtl',
            fields=[
                ('pasting_dtl_id', models.BigAutoField(db_index=True, default=1500100000000, editable=False, primary_key=True, serialize=False)),
                ('qty_per_unit', models.FloatField(blank=True, default=0)),
                ('ss_created_on', models.DateTimeField(blank=True, editable=False, null=True)),
                ('ss_created_session', models.BigIntegerField(blank=True, default=1501000000000, editable=False, null=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('ss_modified_session', models.BigIntegerField(blank=True, default=150200000000, editable=False, null=True)),
                ('component_item_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='component_item2inv_pasting_dtl', to='item_setup.items')),
                ('inv_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='inv_id2pasting_dtl', to='item_pos.invoice_list')),
                ('invdtl_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='invdtl_id2pasting_dtl', to='item_pos.invoicedtl_list')),
                ('item_uom_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='item_uom2inv_pasting_dtl', to='others_setup.item_uom')),
                ('pasting_item_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='pasting_item2inv_pasting_dtl', to='item_setup.items')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2inv_pasting_dtl', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2inv_pasting_dtl', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='pasting_delivery_dtl',
            fields=[
                ('pasting_deli_id', models.BigAutoField(db_index=True, default=1600100000000, editable=False, primary_key=True, serialize=False)),
                ('deliver_qty', models.FloatField(blank=True, default=0)),
                ('is_cancel_qty', models.FloatField(blank=True, default=0)),
                ('ss_created_on', models.DateTimeField(blank=True, editable=False, null=True)),
                ('ss_created_session', models.BigIntegerField(blank=True, default=1601000000000, editable=False, null=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('ss_modified_session', models.BigIntegerField(blank=True, default=160200000000, editable=False, null=True)),
                ('chalan_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='chalan_id2pasting_deli', to='deliver_chalan.delivery_chalan_list')),
                ('chanaldtl_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='chanaldtl_id2pasting_deli', to='deliver_chalan.delivery_chalandtl_list')),
                ('component_item_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='component_item2pasting_deli', to='item_setup.items')),
                ('deliver_store', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='deliver_store2pasting_deli', to='store_setup.store')),
                ('inv_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='inv_id2pasting_deli', to='item_pos.invoice_list')),
                ('invdtl_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='invdtl_id2pasting_deli', to='item_pos.invoicedtl_list')),
                ('item_uom_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='item_uom2pasting_deli', to='others_setup.item_uom')),
                ('pasting_dtl_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='pasting_dtl_id2pasting_deli', to='item_pos.invoice_pasting_dtl')),
                ('pasting_item_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='pasting_item2pasting_deli', to='item_setup.items')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2pasting_deli', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2pasting_deli', to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
