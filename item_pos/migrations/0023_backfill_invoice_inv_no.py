"""
Fill invoice_list.inv_no for invoices saved before inv_no existed.

Number = branch_no + DDMMYYYY (from the invoice's own invoice_date) + 4-digit
sequence, counted per branch per day in the order the invoices were made (inv_id).
Invoices that already have an inv_no are left alone; old ones on the same
branch/day continue after the highest number already used.
"""
from collections import defaultdict

from django.db import migrations

SEQ_WIDTH = 4
DEFAULT_BRANCH_CODE = '00'
BATCH = 1000


def backfill(apps, schema_editor):
    invoice_list = apps.get_model('item_pos', 'invoice_list')
    branchslist = apps.get_model('organizations', 'branchslist')

    branch_codes = {
        b['branch_id']: (str(b['branch_no'] or '').strip() or DEFAULT_BRANCH_CODE)
        for b in branchslist.objects.values('branch_id', 'branch_no')
    }

    # highest sequence already used per prefix (rows that already have inv_no)
    last_seq = defaultdict(int)
    for row in list(invoice_list.objects.exclude(inv_no__isnull=True).exclude(inv_no='')
                    .values('branch_id_id', 'invoice_date', 'inv_no')):
        code = branch_codes.get(row['branch_id_id'], DEFAULT_BRANCH_CODE)
        prefix = f"{code}{row['invoice_date'].strftime('%d%m%Y')}"
        tail = row['inv_no'][len(prefix):] if row['inv_no'].startswith(prefix) else ''
        if tail.isdigit():
            last_seq[prefix] = max(last_seq[prefix], int(tail))

    # read everything first, then write (SQLite cannot safely update a table
    # while a cursor over the same rows is still open)
    rows = list(
        invoice_list.objects
        .filter(inv_no__isnull=True)
        .order_by('inv_id')
        .values_list('inv_id', 'branch_id_id', 'invoice_date')
    )
    pending = []
    for inv_id, branch_pk, inv_date in rows:
        code = branch_codes.get(branch_pk, DEFAULT_BRANCH_CODE)
        prefix = f"{code}{inv_date.strftime('%d%m%Y')}"
        last_seq[prefix] += 1
        pending.append(invoice_list(inv_id=inv_id, inv_no=f"{prefix}{last_seq[prefix]:0{SEQ_WIDTH}d}"))
        if len(pending) >= BATCH:
            invoice_list.objects.bulk_update(pending, ['inv_no'])
            pending = []
    if pending:
        invoice_list.objects.bulk_update(pending, ['inv_no'])


class Migration(migrations.Migration):

    dependencies = [
        ('item_pos', '0022_invoice_list_inv_no'),
        ('organizations', '0016_alter_branchslist_branch_no'),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
