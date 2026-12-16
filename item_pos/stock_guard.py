"""Branch wise stock guard for POS billing.

branchslist.allow_negative_stock
    True  -> billing is allowed even when stock is 0 / goes minus (old behaviour)
    False -> an item can not be billed for more than the stock of its store

The rule lives only in billing_blocks_at_zero() so the direction can be flipped in one place.
Return rows (is_return[] = '1') are never checked: they add stock back.
Stores marked is_not_countable are not checked either (their stock is not tracked).
An item's extended_stock allowance counts as stock.
"""
from collections import OrderedDict

from item_setup.models import items
from stock_list.models import in_stock
from store_setup.models import store

from .pos_return import read_return_flags


class StockBlockedError(Exception):
    """Raised inside the save transaction so nothing of the bill is written."""


def billing_blocks_at_zero(branch):
    """True when this branch must not bill beyond the available stock."""
    return not bool(getattr(branch, 'allow_negative_stock', False))


def _to_float(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def stock_shortages(post, branch):
    """List of {item_name, store_name, available, qty} for rows billed over stock ([] when OK / allowed)."""
    if branch is None or not billing_blocks_at_zero(branch):
        return []

    item_ids = post.getlist('item_id[]')
    store_ids = post.getlist('store_id[]')
    qtys = post.getlist('sales_qty[]')
    rows = list(zip(item_ids, store_ids, qtys))
    return_flags = read_return_flags(post, len(rows))

    # same item + store on more than one row: check the total
    wanted = OrderedDict()
    for row_no, (item_id, store_id, qty) in enumerate(rows):
        if return_flags[row_no] or not item_id or not store_id:
            continue
        q = _to_float(qty)
        if q <= 0:
            continue
        key = (str(item_id), str(store_id))
        wanted[key] = wanted.get(key, 0.0) + q

    shortages = []
    pasting_need = OrderedDict()   # component item_id -> {'qty', 'for': [pasting item names]}
    for (item_id, store_id), qty in wanted.items():
        # pasting item: never in stock itself; its components must be in stock instead
        pasting_obj = items.objects.filter(item_id=item_id, is_pasting=True).first()
        if pasting_obj is not None:
            _add_component_need(pasting_need, pasting_obj, qty, post)
            continue
        store_obj = store.objects.filter(store_id=store_id).first()
        if store_obj is None or store_obj.is_not_countable:
            continue
        # lock the stock rows till the bill is saved (no-op on sqlite)
        available = sum(
            _to_float(s.stock_qty)
            for s in in_stock.objects.select_for_update().filter(item_id=item_id, store_id=store_obj)
        )
        item_obj = items.objects.filter(item_id=item_id).first()
        # an item may carry an extra allowance over stock (items.extended_stock), same as the default POS
        available += _to_float(getattr(item_obj, 'extended_stock', 0))
        if qty > available + 1e-9:
            shortages.append({
                'item_id': item_id,
                'item_name': getattr(item_obj, 'item_name', None) or str(item_id),
                'store_name': getattr(store_obj, 'store_name', '') or str(store_id),
                'available': available,
                'qty': qty,
            })
    shortages.extend(_component_shortages(pasting_need, branch))
    return shortages


def _add_component_need(need, pasting_obj, qty, post):
    """Components of a billed pasting row: the page's list (pasting_data[]) or the Pasting Item Mapping."""
    from .pasting import read_pasting_post, default_components
    sent = read_pasting_post(post).get(str(pasting_obj.item_id))
    comps = sent['components'] if sent is not None else default_components(pasting_obj)
    for c in comps:
        comp_id = str(c.get('component_item_id') or '')
        per = _to_float(c.get('qty_per_unit'))
        if not comp_id or per <= 0:
            continue
        row = need.setdefault(comp_id, {'qty': 0.0, 'for': []})
        row['qty'] += per * qty
        if pasting_obj.item_name not in row['for']:
            row['for'].append(pasting_obj.item_name)


def _component_shortages(need, branch):
    """A component can leave any countable store of the org at delivery, so all of them count."""
    if not need:
        return []
    org_id = getattr(branch, 'org_id_id', None)
    stores = store.objects.filter(is_active=True, is_not_countable=False)
    if org_id:
        stores = stores.filter(org_id=org_id)
    out = []
    for comp_id, row in need.items():
        comp = items.objects.filter(item_id=comp_id).first()
        if comp is None:
            continue
        available = sum(_to_float(s.stock_qty) for s in
                        in_stock.objects.select_for_update().filter(item_id=comp, store_id__in=stores))
        available += _to_float(getattr(comp, 'extended_stock', 0))
        if row['qty'] > available + 1e-9:
            out.append({
                'item_id': comp_id,
                'item_name': '%s [pasting: %s]' % (comp.item_name, ', '.join(row['for'])),
                'store_name': '',
                'available': available,
                'qty': round(row['qty'], 4),
            })
    return out


def ensure_stock_for_billing(post, branch):
    """Raise StockBlockedError (call it inside transaction.atomic) when the branch blocks and stock is short."""
    shortages = stock_shortages(post, branch)
    if not shortages:
        return
    parts = [
        '%s (Stock: %g, Bill Qty: %g)' % (s['item_name'], max(s['available'], 0), s['qty'])
        for s in shortages
    ]
    raise StockBlockedError('Stock not available. Ei branch e stock er beshi billing allow na: ' + ', '.join(parts))
