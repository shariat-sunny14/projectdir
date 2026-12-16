"""Post Order Update <-> Delivery Chalan.

Post Order Update e delivered item er qty komale / item delete korle user nije modal e
bole dey kon chalan line theke koto ferot jabe. Ekhane:
  - delivery_info()      : page e dekhanor jonno prottek invoice row er delivery line
  - return_from_line()   : ekta chalan line theke qty ferot (partial ba puro line)
  - apply_returns()      : page theke asha {chanaldtl_id: qty} list ferot deya
  - drop_empty_chalans() : line na thaka chalan header delete
  - due_delete_block_msg(): due lock thakle X delete atkano message
Kichui automatic ferot jay na: shudhu user je line / qty select kore.
"""
from collections import defaultdict

from item_pos.models import pasting_delivery_dtl
from item_pos.pasting import restore_on_delete
from stock_list.stock_service import sync_line

from .models import delivery_Chalan_list, delivery_Chalandtl_list
from .due_guard import due_chalan_block

EPS = 0.0001


def _f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def line_net(line):
    """Ei chalan line e ekhono koto delivered ache."""
    return round(_f(line.deliver_qty) - _f(line.is_cancel_qty), 4)


def _is_pasting_line(line):
    if pasting_delivery_dtl.objects.filter(chanaldtl_id=line).exists():
        return True
    item = line.item_id if line.item_id_id else None
    return bool(item is not None and getattr(item, 'is_pasting', False))


def delivery_info(invdtl_ids):
    """{invdtl_id: {'delivered': qty, 'lines': [..]}} only for rows that have delivery."""
    out = {}
    if not invdtl_ids:
        return out
    rows = (delivery_Chalandtl_list.objects
            .filter(invdtl_id__in=list(invdtl_ids))
            .select_related('deliver_store', 'chalan_id')
            .order_by('-del_chalan_date', '-chanaldtl_id'))   # shesher delivery age
    pasting_lines = set(pasting_delivery_dtl.objects.filter(chanaldtl_id__in=rows)
                        .values_list('chanaldtl_id', flat=True).distinct())
    by_row = defaultdict(list)
    for r in rows:
        net = line_net(r)
        if net <= EPS:
            continue
        by_row[r.invdtl_id_id].append({
            'chanaldtl_id': r.chanaldtl_id,
            'chalan_id': r.chalan_id_id,
            'date': r.del_chalan_date.strftime('%d-%m-%Y') if r.del_chalan_date else '',
            'store_id': r.deliver_store_id,
            'store_name': (r.deliver_store.store_name if r.deliver_store else '') or '',
            'qty': net,
            'is_pasting': r.chanaldtl_id in pasting_lines,
        })
    for k, lines in by_row.items():
        out[k] = {'delivered': round(sum(x['qty'] for x in lines), 4), 'lines': lines}
    return out


def delivered_qty(invdtl):
    return round(sum(line_net(r) for r in delivery_Chalandtl_list.objects.filter(invdtl_id=invdtl)), 4)


def return_from_line(line, ret_qty, user):
    """Ekta chalan line theke ret_qty ferot. Puro line hole line delete (stock / pasting component ferot).
    Returns (chalan_id, qty_returned, line_deleted)."""
    net = line_net(line)
    ret_qty = round(_f(ret_qty), 4)
    if ret_qty <= EPS:
        return line.chalan_id_id, 0.0, False
    if ret_qty > net + EPS:
        raise ValueError('Chalan %s line e delivered %s, er beshi ferot deya jabe na.' % (line.chalan_id_id, '{:g}'.format(net)))
    chalan_id = line.chalan_id_id

    if ret_qty >= net - EPS:
        # puro line: same as Delivery Chalan > item delete
        if not restore_on_delete(line):
            sync_line(line.item_id, line.deliver_store, 0,
                      source_type='CHALAN', source_id=chalan_id,
                      source_line=line.chanaldtl_id, action='DELETE',
                      legacy_qty=-net, user=user)
        line.delete()
        return chalan_id, net, True

    if _is_pasting_line(line):
        raise ValueError('Pasting item er line theke angshik qty ferot deya jabe na, puro line ferot din.')
    new_net = round(net - ret_qty, 4)
    if line.item_id_id and line.deliver_store_id:
        sync_line(line.item_id, line.deliver_store, -new_net,
                  source_type='CHALAN', source_id=chalan_id,
                  source_line=line.chanaldtl_id, action='PARTIAL_DELETE',
                  legacy_qty=-net, user=user)
    line.deliver_qty = round(_f(line.deliver_qty) - ret_qty, 4)
    line.save(update_fields=['deliver_qty'])
    return chalan_id, ret_qty, False


def drop_empty_chalans(chalan_ids):
    for cid in set(c for c in chalan_ids if c):
        if not delivery_Chalandtl_list.objects.filter(chalan_id=cid).exists():
            delivery_Chalan_list.objects.filter(chalan_id=cid).delete()


def apply_returns(invoice, returns, user):
    """returns: [{'chanaldtl_id': .., 'qty': ..}] from the page. Lines must belong to this invoice.
    Returns a list of text lines for the success message."""
    wanted = {}
    for r in returns or []:
        try:
            cid = int(str(r.get('chanaldtl_id')).strip())
        except (TypeError, ValueError, AttributeError):
            raise ValueError('Delivery ferot er line thik nei. Page reload kore abar korun.')
        q = round(_f(r.get('qty')), 4)
        if q < 0:
            raise ValueError('Ferot qty minus hote parbe na.')
        if q > 0:
            wanted[cid] = round(wanted.get(cid, 0) + q, 4)
    if not wanted:
        return []

    lines = {l.chanaldtl_id: l for l in delivery_Chalandtl_list.objects.select_for_update(of=('self',))
             .filter(chanaldtl_id__in=list(wanted.keys())).select_related('item_id', 'deliver_store')}
    done, touched = [], []
    for cid, q in wanted.items():
        line = lines.get(cid)
        if line is None:
            raise ValueError('Ekta delivery line paowa jayni (hoyto age delete hoye geche). Page reload kore abar korun.')
        if line.inv_id_id != invoice.inv_id:
            raise ValueError('Delivery line ta ei invoice er na.')
        item_name = line.item_id.item_name if line.item_id else ''
        store_name = line.deliver_store.store_name if line.deliver_store else ''
        chalan_id, got, _deleted = return_from_line(line, q, user)
        touched.append(chalan_id)
        done.append('%s: %s ferot (Chalan %s, %s)' % (item_name, '{:g}'.format(got), chalan_id, store_name))
    drop_empty_chalans(touched)
    return done


def due_delete_block_msg(inv, user):
    """Due lock (permission nai) thakle chalan delete hobe na: same rule as Delivery Chalan page."""
    if inv is None:
        return None
    try:
        block = due_chalan_block(inv, inv.branch_id, user)
    except Exception:
        return None
    if not block:
        return None
    return ('এই invoice (%s) এ %s টাকা due আছে এবং আপনার Due Bill Chalan permission নেই। Admin approve না করা পর্যন্ত '
            'delivered item delete করা যাবে না।' % (inv.inv_no or inv.inv_id, '{:,.0f}'.format(block['due'])))
