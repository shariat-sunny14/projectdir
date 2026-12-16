"""Pasting item (board store) helpers.

A pasting item (items.is_pasting = True) is made from other items (gum, atha ...).

Billing      : the components of each pasting row are kept in invoice_pasting_dtl
               (per 1 unit of the pasting item). The page sends them as pasting_data[] (JSON).
Delivery     : the pasting item itself never touches in_stock. Its components leave the
               store picked on the chalan (qty_per_unit x delivered qty) -> pasting_delivery_dtl.
Cancel/Delete: what pasting_delivery_dtl took out goes back to the same store.

The pasting item is only a name for the customer: it is never kept in a store, so its own
in_stock is never touched. A row of an is_pasting item (or a row that already has
invoice_pasting_dtl rows) always delivers through its components. When a bill has no component
list yet (old bill, API caller), the Pasting Item Mapping is copied in at delivery time.
On the chalan side, a chalan detail row with pasting_delivery_dtl rows is a pasting delivery;
an old chalan row without them (delivered before this feature) keeps the old restore behaviour.
"""
import json
from collections import OrderedDict

from django.db.models import F

from item_setup.models import items, item_pasting_map
from others_setup.models import item_uom
from stock_list.models import in_stock
from store_setup.models import store

from .models import invoice_pasting_dtl, pasting_delivery_dtl


class PastingError(Exception):
    """Raised inside a save transaction so nothing is written."""


def _num(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


# ------------------------------------------------------------------ stock
def adjust_stock(item_instance, store_instance, delta, org_instance=None, source_id=None, source_line=None, action='PASTING', user=None):
    """in_stock += delta (minus delta takes stock out), recorded in the stock ledger (stock_service)."""
    from stock_list.stock_service import add_movement
    delta = float(delta or 0)
    if store_instance is None or item_instance is None or abs(delta) < 1e-12:
        return
    add_movement(item_instance, store_instance, delta, source_type='PASTING', source_id=source_id,
                 source_line=source_line, action=action, user=user, org=org_instance)


def default_store_for(item_instance, org_id):
    """The item's default store, else the active store of the org with the most stock of it."""
    if item_instance.default_store_id:
        return item_instance.default_store
    best, best_qty = None, None
    for st in store.objects.filter(org_id=org_id, is_active=True):
        row = in_stock.objects.filter(item_id=item_instance, store_id=st).first()
        qty = _num(row.stock_qty) if row else 0
        if best is None or qty > best_qty:
            best, best_qty = st, qty
    return best


def store_options(item_instance, org_id):
    """[{store_id, store_name, stock_qty, selected}] for a store select on the chalan page."""
    default = default_store_for(item_instance, org_id)
    out = []
    for st in store.objects.filter(org_id=org_id, is_active=True):
        row = in_stock.objects.filter(item_id=item_instance, store_id=st).first()
        out.append({
            'store_id': st.store_id,
            'store_name': st.store_name,
            'stock_qty': _num(row.stock_qty) if row else 0,
            'selected': bool(default and default.store_id == st.store_id),
        })
    return out


def component_stock(item_instance, org_id=None):
    """Stock a component can leave from at delivery: all active countable stores of the org + extended_stock."""
    stores = store.objects.filter(is_active=True, is_not_countable=False)
    if org_id:
        stores = stores.filter(org_id=org_id)
    total = sum(_num(r.stock_qty) for r in in_stock.objects.filter(item_id=item_instance, store_id__in=stores))
    return round(total + _num(getattr(item_instance, 'extended_stock', 0)), 4)


# ------------------------------------------------------------------ billing
def default_components(pasting_item):
    """Components from Pasting Item Mapping (item_setup.item_pasting_map)."""
    rows = item_pasting_map.objects.filter(pasting_item_id=pasting_item, is_active=True).select_related(
        'component_item_id', 'item_uom_id').order_by('pasting_map_id')
    return [{
        'component_item_id': r.component_item_id.item_id,
        'qty_per_unit': float(r.qty or 0),
        'uom_id': r.item_uom_id_id or r.component_item_id.item_uom_id_id,
    } for r in rows if r.component_item_id and r.component_item_id.is_active]


def component_json(comp_item, qty_per_unit, uom_obj):
    return {
        'component_item_id': comp_item.item_id,
        'component_item_no': comp_item.item_no or '',
        'component_item_name': comp_item.item_name or '',
        'qty_per_unit': qty_per_unit,
        'uom_id': uom_obj.item_uom_id if uom_obj else '',
        'uom_name': uom_obj.item_uom_name if uom_obj else '',
    }


def components_for_page(pasting_item, invdtl=None):
    """What the billing / post order update modal shows: the bill's own list, else the mapping."""
    if invdtl is not None:
        rows = list(invoice_pasting_dtl.objects.filter(invdtl_id=invdtl).select_related(
            'component_item_id', 'item_uom_id').order_by('pasting_dtl_id'))
        if rows:
            return 'invoice', [component_json(r.component_item_id, r.qty_per_unit, r.item_uom_id) for r in rows]
    out = []
    for c in default_components(pasting_item):
        comp = items.objects.filter(item_id=c['component_item_id']).first()
        uom_obj = item_uom.objects.filter(item_uom_id=c['uom_id']).first() if c['uom_id'] else None
        if comp:
            out.append(component_json(comp, c['qty_per_unit'], uom_obj))
    return 'mapping', out


def read_pasting_post(post):
    """pasting_data[] -> OrderedDict(item_id -> {'components': [...], 'save_default': bool})."""
    out = OrderedDict()
    for raw in post.getlist('pasting_data[]'):
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except (TypeError, ValueError):
            continue
        item_id = str(obj.get('item_id') or '').strip()
        if not item_id:
            continue
        comps = []
        for c in obj.get('components') or []:
            comps.append({
                'component_item_id': str(c.get('component_item_id') or '').strip(),
                'qty_per_unit': _num(c.get('qty_per_unit')),
                'uom_id': str(c.get('uom_id') or '').strip(),
            })
        out[item_id] = {'components': comps, 'save_default': bool(obj.get('save_default'))}
    return out


def _clean_components(pasting_item, comps):
    cleaned, seen = [], set()
    for c in comps:
        comp = items.objects.filter(item_id=c['component_item_id']).first() if c['component_item_id'].isdigit() else None
        if comp is None:
            raise PastingError(f'{pasting_item.item_name}: component item not found')
        if comp.item_id == pasting_item.item_id:
            raise PastingError(f'{pasting_item.item_name}: an item can not be its own component')
        if comp.item_id in seen:
            raise PastingError(f'{pasting_item.item_name}: {comp.item_name} added more than once')
        if c['qty_per_unit'] <= 0:
            raise PastingError(f'{pasting_item.item_name}: qty of {comp.item_name} must be greater than 0')
        seen.add(comp.item_id)
        uom_obj = None
        if c['uom_id'].isdigit():
            uom_obj = item_uom.objects.filter(item_uom_id=c['uom_id']).first()
        if uom_obj is None:
            uom_obj = comp.item_uom_id
        cleaned.append((comp, c['qty_per_unit'], uom_obj))
    return cleaned


def _save_as_default(pasting_item, cleaned, user):
    """Billing page "Save as default": the mapping of the pasting item becomes this list."""
    existing = {m.component_item_id_id: m for m in item_pasting_map.objects.filter(pasting_item_id=pasting_item)}
    for comp, qty, uom_obj in cleaned:
        row = existing.pop(comp.item_id, None)
        if row is None:
            row = item_pasting_map(pasting_item_id=pasting_item, component_item_id=comp, ss_creator=user)
        row.org_id = pasting_item.org_id
        row.qty = qty
        row.item_uom_id = uom_obj
        row.is_active = True
        row.ss_modifier = user
        row.save()
    for old in existing.values():
        old.delete()


def save_invoice_pasting(invoice, post, user):
    """Write invoice_pasting_dtl for every pasting row of the bill (billing save and post order update).

    - page sent a list for the item  -> that list (replaces the old one)
    - page sent nothing and no rows yet -> the mapping (old pages / API callers)
    A pasting row must have at least one component, so its delivery always goes through the pasting flow.
    """
    from .models import invoicedtl_list

    page_data = read_pasting_post(post)
    pasting_rows = invoicedtl_list.objects.filter(inv_id=invoice, is_return=False, item_id__is_pasting=True).select_related('item_id')

    for invdtl in pasting_rows:
        pasting_item = invdtl.item_id
        sent = page_data.get(str(pasting_item.item_id))
        existing = list(invoice_pasting_dtl.objects.filter(invdtl_id=invdtl))

        if sent is None:
            if existing:
                continue  # untouched
            comps = [{'component_item_id': str(c['component_item_id']), 'qty_per_unit': c['qty_per_unit'],
                      'uom_id': str(c['uom_id'] or '')} for c in default_components(pasting_item)]
            save_default = False
        else:
            comps = sent['components']
            save_default = sent['save_default']

        cleaned = _clean_components(pasting_item, comps)
        if not cleaned:
            raise PastingError(f'{pasting_item.item_name}: pasting item er jonno kompokkhe ekta component dite hobe')

        by_comp = {r.component_item_id_id: r for r in existing}
        for comp, qty, uom_obj in cleaned:
            row = by_comp.pop(comp.item_id, None)
            if row is None:
                row = invoice_pasting_dtl(inv_id=invoice, invdtl_id=invdtl, pasting_item_id=pasting_item,
                                          component_item_id=comp, ss_creator=user)
            row.qty_per_unit = qty
            row.item_uom_id = uom_obj
            row.ss_modifier = user
            row.save()
        for old in by_comp.values():
            # delivered history keeps its own copy of item / store / qty
            pasting_delivery_dtl.objects.filter(pasting_dtl_id=old).update(pasting_dtl_id=None)
            old.delete()

        if save_default:
            _save_as_default(pasting_item, cleaned, user)


def drop_invoice_pasting(invdtl):
    """An invoice detail row is deleted (post order update): forget its component list."""
    rows = invoice_pasting_dtl.objects.filter(invdtl_id=invdtl)
    pasting_delivery_dtl.objects.filter(pasting_dtl_id__in=rows).update(pasting_dtl_id=None)
    rows.delete()


def is_pasting_row(invdtl):
    """The row is a pasting row: the item is a pasting item, or the bill already has its component list."""
    if invdtl is None:
        return False
    if invdtl.item_id_id and getattr(invdtl.item_id, 'is_pasting', False):
        return True
    return invoice_pasting_dtl.objects.filter(invdtl_id=invdtl).exists()


def uses_pasting_flow(invdtl):
    return is_pasting_row(invdtl)


def ensure_invoice_pasting(invdtl, user=None):
    """A pasting row without a component list gets the mapping. Returns the number of component rows."""
    count = invoice_pasting_dtl.objects.filter(invdtl_id=invdtl).count()
    if count or not invdtl.item_id_id:
        return count
    pasting_item = invdtl.item_id
    for c in default_components(pasting_item):
        comp = items.objects.filter(item_id=c['component_item_id']).first()
        if comp is None or comp.item_id == pasting_item.item_id:
            continue
        uom_obj = item_uom.objects.filter(item_uom_id=c['uom_id']).first() if c['uom_id'] else None
        invoice_pasting_dtl.objects.create(
            inv_id=invdtl.inv_id, invdtl_id=invdtl, pasting_item_id=pasting_item, component_item_id=comp,
            item_uom_id=uom_obj or comp.item_uom_id, qty_per_unit=c['qty_per_unit'],
            ss_creator=user, ss_modifier=user)
        count += 1
    return count


def delivered_components(invdtl):
    """What already left the stores for this row: [{item_no, item_name, uom_name, store_name, qty}]."""
    out = OrderedDict()
    for r in pasting_delivery_dtl.objects.filter(invdtl_id=invdtl).select_related(
            'component_item_id', 'item_uom_id', 'deliver_store').order_by('pasting_deli_id'):
        net = _num(r.deliver_qty) - _num(r.is_cancel_qty)
        if net <= 0:
            continue
        key = (r.component_item_id_id, r.deliver_store_id)
        if key not in out:
            out[key] = {
                'item_no': r.component_item_id.item_no if r.component_item_id else '',
                'item_name': r.component_item_id.item_name if r.component_item_id else '',
                'uom_name': r.item_uom_id.item_uom_name if r.item_uom_id else '',
                'store_name': r.deliver_store.store_name if r.deliver_store else '',
                'qty': 0.0,
            }
        out[key]['qty'] = round(out[key]['qty'] + net, 4)
    return list(out.values())


def delivered_stores_of(chalandtl):
    """Store names the components of a pasting chalan row left from ('' when not a pasting delivery)."""
    names = []
    for r in pasting_delivery_dtl.objects.filter(chanaldtl_id=chalandtl).select_related('deliver_store'):
        n = r.deliver_store.store_name if r.deliver_store else ''
        if n and n not in names:
            names.append(n)
    return ', '.join(names)


# ------------------------------------------------------------------ delivery
def read_store_choices(post):
    """pasting_store[] = "invdtl_id|component_item_id|store_id|qty" (one per component line on the chalan page;
    a component cloned to more stores sends more lines). qty is what the user typed ('' = not given).
    -> {(invdtl_id, comp_id): [(store_id, qty or None), ...]}"""
    out = {}
    for raw in post.getlist('pasting_store[]'):
        parts = [p.strip() for p in str(raw or '').split('|')]
        if len(parts) not in (3, 4) or not all(p.isdigit() for p in parts[:3]):
            continue
        qty = None
        if len(parts) == 4 and parts[3] != '':
            try:
                qty = float(parts[3])
            except ValueError:
                raise PastingError('Pasting component er qty thik na')
            if qty < 0:
                raise PastingError('Pasting component er qty minus hote parbe na')
        out.setdefault((parts[0], parts[1]), []).append((parts[2], qty))
    return out


def delivered_by_component(invdtl):
    """{component_item_id: qty already out (net of cancel)} for a pasting row."""
    out = {}
    for r in pasting_delivery_dtl.objects.filter(invdtl_id=invdtl).only('component_item_id', 'deliver_qty', 'is_cancel_qty'):
        if not r.component_item_id_id:
            continue
        out[r.component_item_id_id] = round(out.get(r.component_item_id_id, 0.0) + _num(r.deliver_qty) - _num(r.is_cancel_qty), 6)
    return out


def page_sent_components(invdtl, store_choices):
    """True when the chalan page sent component lines (pasting_store[]) for this row."""
    key = str(invdtl.invdtl_id)
    return any(k[0] == key for k in store_choices)


def plan_component_delivery(invdtl, store_choices, user=None):
    """Chalan page delivery of a pasting row: the components typed on the page decide it.

    The pasting item itself is not delivered by its own qty. It counts as delivered only as far as
    its components are out: units = min over components of (component qty out / qty per unit).
    A component with 0 stays pending, and the row (so the chalan) stays pending until every
    component is fully out.

    Returns (main_qty_for_this_chalan, component_qty_this_time). The first can be 0 (a part of the
    components left, not a full unit yet): the chalan still gets the row, so it prints.
    """
    from django.db.models import Sum, F, FloatField, ExpressionWrapper
    from deliver_chalan.models import delivery_Chalandtl_list

    if not ensure_invoice_pasting(invdtl, user):
        name = invdtl.item_id.item_name if invdtl.item_id_id else ''
        raise PastingError(f'{name}: pasting item er kono component nai. Pasting Item Mapping ba Post Order Update theke component add korun.')
    sold = _num(invdtl.qty) - _num(invdtl.is_cancel_qty)
    before = delivered_by_component(invdtl)
    this_total = 0.0
    units = None
    all_full = True
    for prow in invoice_pasting_dtl.objects.filter(invdtl_id=invdtl).select_related('component_item_id'):
        comp = prow.component_item_id
        if comp is None:
            continue
        per = _num(prow.qty_per_unit)
        need = round(per * sold, 6)
        now = sum(_num(q) for _st, q in store_choices.get((str(invdtl.invdtl_id), str(comp.item_id)), []))
        done = before.get(comp.item_id, 0.0)
        if now > 0 and done + now > need + 1e-6:
            raise PastingError(f'{comp.item_name}: delivery qty {round(now, 4)} is more than pending qty {round(max(need - done, 0), 4)}.')
        this_total += now
        after = done + now
        if after < need - 1e-6:
            all_full = False
        u = (after / per) if per > 0 else sold
        units = u if units is None else min(units, u)
    if units is None:
        units = 0.0
    main_after = sold if all_full else min(sold, round(units, 4))
    already = delivery_Chalandtl_list.objects.filter(invdtl_id=invdtl).aggregate(
        t=Sum(ExpressionWrapper(F('deliver_qty') - F('is_cancel_qty'), output_field=FloatField())))['t'] or 0.0
    return max(0.0, round(main_after - _num(already), 4)), round(this_total, 6)


def consume_on_delivery(chalan, chalandtl, deli_qty, store_choices, user, org_instance=None, only_sent=False):
    """Components of a delivered pasting row leave their stores. Returns True when the pasting flow was used.

    only_sent=True (chalan page): only the component lines the page sent leave, with their typed qty;
    a component the page did not send (or sent with 0) does not leave."""
    invdtl = chalandtl.invdtl_id
    if not is_pasting_row(invdtl):
        return False
    if not ensure_invoice_pasting(invdtl, user):
        name = invdtl.item_id.item_name if invdtl.item_id_id else ''
        raise PastingError(f'{name}: pasting item er kono component nai. Pasting Item Mapping ba Post Order Update theke component add korun.')
    deli_qty = _num(deli_qty)
    org_id = invdtl.inv_id.org_id_id if invdtl.inv_id_id else None
    for prow in invoice_pasting_dtl.objects.filter(invdtl_id=invdtl).select_related('component_item_id'):
        comp = prow.component_item_id
        if comp is None:
            continue
        default_qty = round(_num(prow.qty_per_unit) * deli_qty, 6)
        lines = store_choices.get((str(invdtl.invdtl_id), str(comp.item_id)))
        if not lines:
            if only_sent:
                continue
            lines = [(None, None)]
        for store_id, typed_qty in lines:
            if only_sent and typed_qty is None:
                continue
            qty = default_qty if typed_qty is None else round(typed_qty, 6)
            if qty <= 0:
                continue
            store_obj = store.objects.filter(store_id=store_id).first() if store_id else None
            if store_obj is None:
                store_obj = default_store_for(comp, org_id)
            if store_obj is None:
                raise PastingError(f'{comp.item_name}: no store found for pasting delivery')
            pasting_delivery_dtl.objects.create(
                chalan_id=chalan,
                chanaldtl_id=chalandtl,
                inv_id=invdtl.inv_id,
                invdtl_id=invdtl,
                pasting_dtl_id=prow,
                pasting_item_id=prow.pasting_item_id,
                component_item_id=comp,
                item_uom_id=prow.item_uom_id,
                deliver_store=store_obj,
                deliver_qty=qty,
                ss_creator=user,
                ss_modifier=user,
            )
            adjust_stock(comp, store_obj, -qty, org_instance, source_id=chalan.chalan_id,
                         source_line=chalandtl.chanaldtl_id, action='DELIVERY', user=user)
    return True


def _is_pasting_item(chalandtl):
    item = chalandtl.item_id if chalandtl is not None and chalandtl.item_id_id else None
    return bool(item is not None and getattr(item, 'is_pasting', False))


def is_pasting_delivery(chalandtl):
    return pasting_delivery_dtl.objects.filter(chanaldtl_id=chalandtl).exists()


def restore_on_cancel(chalandtl, cancel_qty, user=None):
    """Part (or all) of a delivered pasting row is cancelled: the same share of its components goes back.

    Returns True when chalandtl is a pasting delivery (the caller then skips the item's own stock).
    """
    rows = list(pasting_delivery_dtl.objects.filter(chanaldtl_id=chalandtl))
    if not rows:
        # a pasting item is never kept in a store: nothing of its own goes back
        return _is_pasting_item(chalandtl)
    delivered = _num(chalandtl.deliver_qty)
    if delivered <= 0:
        return True
    share = min(_num(cancel_qty) / delivered, 1.0)
    for r in rows:
        left = _num(r.deliver_qty) - _num(r.is_cancel_qty)
        q = min(round(_num(r.deliver_qty) * share, 6), left)
        if q <= 0:
            continue
        r.is_cancel_qty = _num(r.is_cancel_qty) + q
        if user is not None:
            r.ss_modifier = user
        r.save()
        adjust_stock(r.component_item_id, r.deliver_store, q, source_id=chalandtl.chalan_id_id,
                     source_line=chalandtl.chanaldtl_id, action='CANCEL', user=user)
    return True


def restore_on_delete(chalandtl):
    """A delivered pasting row is deleted: what is still out goes back, the rows are removed.

    Returns True when chalandtl was a pasting delivery (the caller then skips the item's own stock).
    """
    rows = list(pasting_delivery_dtl.objects.filter(chanaldtl_id=chalandtl))
    if not rows:
        return _is_pasting_item(chalandtl)
    for r in rows:
        left = _num(r.deliver_qty) - _num(r.is_cancel_qty)
        if left > 0:
            adjust_stock(r.component_item_id, r.deliver_store, left, source_id=chalandtl.chalan_id_id,
                         source_line=chalandtl.chanaldtl_id, action='DELETE')
        r.delete()
    return True


def pasting_rows_for_chalan(chalan_ids=None, inv_id=None):
    """Rows for the Pasting Chalan print, grouped by pasting item."""
    qs = pasting_delivery_dtl.objects.select_related(
        'pasting_item_id', 'component_item_id', 'item_uom_id', 'deliver_store', 'chanaldtl_id')
    if chalan_ids:
        qs = qs.filter(chalan_id__in=chalan_ids)
    if inv_id:
        qs = qs.filter(inv_id=inv_id)
    groups = OrderedDict()
    for r in qs.order_by('chanaldtl_id', 'pasting_deli_id'):
        net = _num(r.deliver_qty) - _num(r.is_cancel_qty)
        if net <= 0:
            continue
        key = r.chanaldtl_id_id
        if key not in groups:
            ch = r.chanaldtl_id
            groups[key] = {
                'pasting_item_no': r.pasting_item_id.item_no if r.pasting_item_id else '',
                'pasting_item_name': r.pasting_item_id.item_name if r.pasting_item_id else '',
                'pasting_qty': (_num(ch.deliver_qty) - _num(ch.is_cancel_qty)) if ch else 0,
                'components': [],
            }
        groups[key]['components'].append({
            'item_no': r.component_item_id.item_no if r.component_item_id else '',
            'item_name': r.component_item_id.item_name if r.component_item_id else '',
            'qty': round(net, 4),
            'uom_name': r.item_uom_id.item_uom_name if r.item_uom_id else '',
            'store_name': r.deliver_store.store_name if r.deliver_store else '',
        })
    return list(groups.values())
