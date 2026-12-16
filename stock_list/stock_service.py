"""
Stock service: the ONLY place that should change in_stock.stock_qty.

Every change writes one stock_movement (ledger) row in the same database transaction, so a stock
change without a record (or a record without a stock change) cannot happen.

Two ways to move stock:

  add_movement(...)  plain + / - (a new document line that moves stock once: GRN approve, PO receive ...)

  sync_line(...)     "this document line should now have moved target_qty in total".
                     The ledger is read for what this line has already moved and only the difference is
                     posted. A double click / retry / second tab finds the difference 0 and changes nothing;
                     a cancel or unapprove can never give back more than was taken.

  legacy_qty (sync_line): lines created before the ledger existed have no ledger rows. Pass what the old
  code had already posted for that line (e.g. a grocery bill row: -(qty - old cancel qty)). The first time
  such a line is touched, that amount is written as a 'MIGRATE' row WITHOUT changing in_stock, then the
  difference is posted. So old bills / GRNs keep working after the update, with no stock jump.

Always call these inside transaction.atomic() (they open a savepoint themselves too).
"""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import F, Sum

from stock_list.models import in_stock, stock_movement
from store_setup.models import store as store_model

EPS = Decimal('0.00005')
Q4 = Decimal('0.0001')


class StockError(Exception):
    """Raise inside transaction.atomic(): everything of the request is rolled back."""


def _dec(v):
    try:
        return Decimal(str(float(v or 0))).quantize(Q4, rounding=ROUND_HALF_UP)
    except (TypeError, ValueError, ArithmeticError):
        return Decimal('0')


def _pk(obj):
    return getattr(obj, 'pk', obj)


def _store_obj(store):
    if store is None:
        return None
    if isinstance(store, store_model):
        return store
    return store_model.objects.filter(pk=store).first()


def _lock_row(item_id, store_obj, org_id=None):
    """Lock (or create) the in_stock row of item + store. With duplicate rows, the oldest row is used."""
    rows = list(in_stock.objects.select_for_update().filter(item_id=item_id, store_id=store_obj).order_by('in_stock_id'))
    if rows:
        row = rows[0]
        if row.org_id_id is None and (org_id or store_obj.org_id_id):
            in_stock.objects.filter(pk=row.pk).update(org_id=org_id or store_obj.org_id_id)
        return row
    return in_stock.objects.create(
        org_id_id=store_obj.org_id_id or org_id,
        item_id_id=item_id,
        store_id=store_obj,
        stock_qty=0,
    )


def posted_qty(source_type, source_line, item, store):
    """What this document line has moved so far (ledger sum)."""
    t = stock_movement.objects.filter(
        source_type=source_type, source_line=source_line,
        item_id=_pk(item), store_id=_pk(store),
    ).aggregate(t=Sum('qty'))['t']
    return t or Decimal('0')


def _write(row, store_obj, item_id, qty, source_type, source_id, source_line, action, user, org_id, remarks, apply=True):
    if apply:
        in_stock.objects.filter(pk=row.pk).update(stock_qty=F('stock_qty') + float(qty))
    balance = in_stock.objects.filter(pk=row.pk).values_list('stock_qty', flat=True).first()
    return stock_movement.objects.create(
        org_id_id=store_obj.org_id_id or org_id,
        branch_id_id=getattr(store_obj, 'branch_id_id', None),
        item_id_id=item_id,
        store_id=store_obj,
        qty=qty,
        source_type=source_type,
        source_id=source_id,
        source_line=source_line,
        action=action,
        balance_after=balance,
        remarks=(remarks or '')[:200] or None,
        created_by=user if getattr(user, 'is_authenticated', False) else None,
    )


def add_movement(item, store, qty, *, source_type, action, source_id=None, source_line=None,
                 user=None, org=None, remarks=''):
    """in_stock += qty (minus qty takes stock out) and one ledger row. Returns the ledger row (None if qty 0)."""
    qty = _dec(qty)
    store_obj = _store_obj(store)
    item_id = _pk(item)
    if store_obj is None or item_id is None or abs(qty) < EPS:
        return None
    with transaction.atomic():
        row = _lock_row(item_id, store_obj, _pk(org))
        return _write(row, store_obj, item_id, qty, source_type, source_id, source_line, action, user, _pk(org), remarks)


def sync_line(item, store, target_qty, *, source_type, source_line, action, source_id=None,
              legacy_qty=None, user=None, org=None, remarks=''):
    """Make this line's total stock effect equal target_qty; post only the difference. Returns the difference."""
    store_obj = _store_obj(store)
    item_id = _pk(item)
    if store_obj is None or item_id is None:
        return Decimal('0')
    with transaction.atomic():
        # lock first: two requests for the same item/store wait for each other here
        row = _lock_row(item_id, store_obj, _pk(org))
        has_history = stock_movement.objects.filter(
            source_type=source_type, source_line=source_line, item_id=item_id, store_id=store_obj).exists()
        if not has_history and legacy_qty is not None and abs(_dec(legacy_qty)) >= EPS:
            # old line (before the ledger): record what the old code already moved, stock unchanged
            _write(row, store_obj, item_id, _dec(legacy_qty), source_type, source_id, source_line,
                   'MIGRATE', user, _pk(org), 'posted before stock ledger', apply=False)
        delta = _dec(target_qty) - posted_qty(source_type, source_line, item_id, store_obj)
        if abs(delta) < EPS:
            return Decimal('0')
        _write(row, store_obj, item_id, delta, source_type, source_id, source_line, action, user, _pk(org), remarks)
        return delta
