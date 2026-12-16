# Item-wise Reconciliation Type.
# Adds a nullable column and copies the header type into the existing item rows.
# It does not touch any stock quantity.

from django.db import migrations, models


def copy_header_type(apps, schema_editor):
    Dtl = apps.get_model('stock_reconciliation', 'item_reconciliationdtl')
    Hdr = apps.get_model('stock_reconciliation', 'item_reconciliation')
    for h in Hdr.objects.exclude(recon_type__isnull=True).only('recon_id', 'recon_type'):
        Dtl.objects.filter(recon_id=h.recon_id, recon_type__isnull=True).update(recon_type=h.recon_type)


class Migration(migrations.Migration):

    dependencies = [
        ('stock_reconciliation', '0003_alter_item_reconciliationdtl_recon_qty_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='item_reconciliationdtl',
            name='recon_type',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.RunPython(copy_header_type, migrations.RunPython.noop),
    ]
