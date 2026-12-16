"""Branch wise stock guard for Delivery Chalan (auto chalan from a bill and manual chalan).

branchslist.allow_negative_stock_chalan
    True  -> a chalan can deliver even when the store stock goes minus (old behaviour, default)
    False -> a chalan can not take an item's store stock below 0 (items.extended_stock counts as stock)

Called at the end of the save transaction, after the stock moves are written: when a store would be
minus, ChalanStockBlocked is raised and the whole chalan rolls back.
Pasting items are never in stock themselves; their components (pasting_delivery_dtl) are checked.
Stores marked is_not_countable are not checked.
"""
from django.db.models import Sum

from item_pos.models import pasting_delivery_dtl
from stock_list.models import in_stock
from .models import delivery_Chalandtl_list


class ChalanStockBlocked(Exception):
    """Raised inside transaction.atomic so nothing of the chalan is written."""


def chalan_blocks_negative(branch):
    """True when this branch must not deliver beyond the available stock."""
    if branch is None:
        return False
    return not bool(getattr(branch, 'allow_negative_stock_chalan', True))


def _f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def ensure_chalan_stock(chalan, branch):
    """Raise ChalanStockBlocked when the branch blocks and a store of this chalan went below 0."""
    if chalan is None or not chalan_blocks_negative(branch):
        return

    pairs = {}  # (item_id, store_id) -> (item, store)
    pasting_lines = set(pasting_delivery_dtl.objects.filter(chalan_id=chalan).values_list('chanaldtl_id', flat=True))
    for d in delivery_Chalandtl_list.objects.filter(chalan_id=chalan).select_related('item_id', 'deliver_store'):
        if d.chanaldtl_id in pasting_lines or d.item_id is None or d.deliver_store is None:
            continue
        if getattr(d.item_id, 'is_pasting', False):
            continue
        if _f(d.deliver_qty) - _f(d.is_cancel_qty) <= 0:
            continue
        pairs[(d.item_id_id, d.deliver_store_id)] = (d.item_id, d.deliver_store)
    for r in pasting_delivery_dtl.objects.filter(chalan_id=chalan).select_related('component_item_id', 'deliver_store'):
        if r.component_item_id is None or r.deliver_store is None:
            continue
        if _f(r.deliver_qty) - _f(r.is_cancel_qty) <= 0:
            continue
        pairs[(r.component_item_id_id, r.deliver_store_id)] = (r.component_item_id, r.deliver_store)

    short = []
    for (item_id, store_id), (item, st) in pairs.items():
        if getattr(st, 'is_not_countable', False):
            continue
        balance = _f(in_stock.objects.filter(item_id=item_id, store_id=store_id).aggregate(t=Sum('stock_qty'))['t'])
        allowance = _f(getattr(item, 'extended_stock', 0))
        if balance + allowance < -1e-9:
            short.append('%s @ %s: %g qty stock kom' % (item.item_name, st.store_name, round(-(balance + allowance), 4)))
    if short:
        raise ChalanStockBlocked('Stock not available. Ei branch e stock er beshi chalan delivery allow na: ' + ', '.join(short))


class ChalanRowShort(Exception):
    """One chalan line is over stock: only that line (its savepoint) is rolled back."""


def row_stock_short(chalan_dtl, branch):
    """'' when this one delivery line is fine, else a short text. Call it after the line's stock moves."""
    if chalan_dtl is None or not chalan_blocks_negative(branch):
        return ''
    pairs = {}
    comps = list(pasting_delivery_dtl.objects.filter(chanaldtl_id=chalan_dtl).select_related('component_item_id', 'deliver_store'))
    if comps:
        for r in comps:
            if r.component_item_id is None or r.deliver_store is None or _f(r.deliver_qty) - _f(r.is_cancel_qty) <= 0:
                continue
            pairs[(r.component_item_id_id, r.deliver_store_id)] = (r.component_item_id, r.deliver_store)
    elif chalan_dtl.item_id is not None and chalan_dtl.deliver_store is not None \
            and not getattr(chalan_dtl.item_id, 'is_pasting', False) \
            and _f(chalan_dtl.deliver_qty) - _f(chalan_dtl.is_cancel_qty) > 0:
        pairs[(chalan_dtl.item_id_id, chalan_dtl.deliver_store_id)] = (chalan_dtl.item_id, chalan_dtl.deliver_store)
    short = []
    for (item_id, store_id), (item, st) in pairs.items():
        if getattr(st, 'is_not_countable', False):
            continue
        balance = _f(in_stock.objects.filter(item_id=item_id, store_id=store_id).aggregate(t=Sum('stock_qty'))['t'])
        allowance = _f(getattr(item, 'extended_stock', 0))
        if balance + allowance < -1e-9:
            short.append('%s @ %s (%g kom)' % (item.item_name, st.store_name, round(-(balance + allowance), 4)))
    if not short:
        return ''
    head = chalan_dtl.item_id.item_name if chalan_dtl.item_id else ''
    if comps and head:
        return '%s [pasting: %s]' % (head, ', '.join(short))
    return ', '.join(short)


class StockDryRun(Exception):
    """stock_check=1 (chalan page confirmation modal): the save is run and rolled back, only the lines
    without stock are told, nothing is written."""
    def __init__(self, skipped, ok_count):
        super().__init__('stock check')
        self.skipped = list(skipped)
        self.ok_count = ok_count


def dry_run_response(e):
    from django.http import JsonResponse
    return JsonResponse({'status': 'stock_check', 'short': e.skipped, 'ok_count': e.ok_count})
