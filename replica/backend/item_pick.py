"""
Replica: invoice / chalan er kon item ta UI te dekhabe.

Age sobcheye choto invdtl_id / chanaldtl_id (1st row) dekhano hoto. Ekhon:
  - cancel item (is_cancel, ba puro qty cancel) ar return item (is_return) bad,
  - baki item gulor moddhe sobcheye kom sales_rate er item (soman hole choto id).
Database e kichu change hoy na.
"""
from deliver_chalan.models import delivery_Chalandtl_list
from item_pos.models import invoicedtl_list

EPS = 1e-9


def invoice_item_active(d):
    """Cancel / return na, ar kichu qty baki ache."""
    if d is None or d.is_cancel or d.is_return:
        return False
    return float(d.qty or 0) - float(d.is_cancel_qty or 0) > EPS


def _invoice_key(d):
    return (float(d.sales_rate or 0), d.invdtl_id)


def pick_invoice_item(invoice):
    """Invoice er sobcheye kom sales_rate er item (cancel / return bad). Na thakle None."""
    rows = invoicedtl_list.objects.filter(
        inv_id=invoice, is_cancel=False, is_return=False
    ).select_related('item_id', 'item_id__item_uom_id')
    return min((d for d in rows if invoice_item_active(d)), key=_invoice_key, default=None)


def pick_invoice_items(inv_ids):
    """{inv_id: sobcheye kom sales_rate er item} (cancel / return bad)."""
    result = {}
    rows = invoicedtl_list.objects.filter(
        inv_id__in=inv_ids, is_cancel=False, is_return=False
    ).select_related('item_id', 'item_id__item_uom_id')
    for d in rows:
        if not invoice_item_active(d):
            continue
        cur = result.get(d.inv_id_id)
        if cur is None or _invoice_key(d) < _invoice_key(cur):
            result[d.inv_id_id] = d
    return result


def _chalan_rate(row):
    """Invoice chalan: invoice item er sales_rate. Manual chalan (invoice nai): item er sales_price."""
    if row.invdtl_id_id and row.invdtl_id is not None:
        return float(row.invdtl_id.sales_rate or 0)
    try:
        return float(row.item_id.sales_price) if row.item_id_id else float('inf')
    except (TypeError, ValueError):
        return float('inf')


def chalan_row_active(row):
    """Delivery cancel / minus (return) row bad, ar invoice item cancel / return holeo bad."""
    if float(row.deliver_qty or 0) - float(row.is_cancel_qty or 0) <= EPS:
        return False
    if row.invdtl_id_id and not invoice_item_active(row.invdtl_id):
        return False
    return True


def pick_chalan_row(chalan):
    """Chalan er sobcheye kom sales_rate er delivery row (cancel / return bad). Na thakle None."""
    rows = delivery_Chalandtl_list.objects.filter(chalan_id=chalan).select_related(
        'invdtl_id', 'item_id', 'item_id__item_uom_id', 'deliver_store', 'chalan_id')
    return min((r for r in rows if chalan_row_active(r)),
               key=lambda r: (_chalan_rate(r), r.chanaldtl_id), default=None)


def pick_chalan_rows(chalan):
    """pick_chalan_row er list rup ([] ba [row]), purono [:1] er jaygay."""
    row = pick_chalan_row(chalan)
    return [row] if row is not None else []
