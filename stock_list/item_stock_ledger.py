"""
Item Wise Stock Details report (item_wise_stock_report_view).

Every stock movement of ONE item, grouped by source, with the document no, party, store and rate,
plus a "View" API that returns the whole document (header + all of its lines).

Stock rules (same as the screens that change in_stock):
  IN  : opening stock, GRN (qty + bonus), recon ADD, manual return receive, local purchase,
        stock transfer IN, POS / refund sales return rows (invoicedtl.is_return)
  OUT : delivery chalan (auto) and APPROVED manual chalan (deliver - cancel), recon SUB,
        LP return (returned - cancelled), GRN return (returned - cancelled), stock transfer OUT,
        direct sales (qty - cancel) for organizations that do NOT use delivery chalan
        (with delivery chalan the stock leaves at the chalan, not at the bill)
A manual chalan that is still a draft (not approved) never touched in_stock, so it is left out.
"""
from datetime import date, datetime

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from G_R_N_with_without.models import without_GRN, without_GRNdtl
from deliver_chalan.models import delivery_Chalan_list, delivery_Chalandtl_list
from item_pos.models import invoice_list, invoicedtl_list
from item_setup.models import items
from local_purchase.models import local_purchase, local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receive, manual_return_receivedtl
from opening_stock.models import opening_stock, opening_stockdtl
from stock_list.models import in_stock
from stock_reconciliation.models import item_reconciliation, item_reconciliationdtl
from store_transfers.models import stock_transfer_list, stock_transfer_listdtl
from without_G_R_N_return.models import grn_return_details


# --------------------------------------------------------------------------- helpers
def _d(value):
    """Any date / datetime / 'YYYY-MM-DD...' string -> date (or None)."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip()[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def _f(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _n(value):
    """Tidy number for JSON: 10.0 -> 10, 2.5 -> 2.5."""
    value = round(_f(value), 3)
    return int(value) if value == int(value) else value


def _store_name(obj):
    return obj.store_name if obj else ''


def _reg_name(reg, fallback=''):
    if reg:
        return reg.full_name or fallback or ''
    return fallback or ''


def _inv_no(inv):
    if not inv:
        return ''
    return inv.inv_no or str(inv.inv_id)


def _inv_party(inv):
    if not inv:
        return ''
    return _reg_name(inv.reg_id, inv.customer_name)


def _user(u):
    if not u:
        return ''
    name = (getattr(u, 'first_name', '') or '') + ' ' + (getattr(u, 'last_name', '') or '')
    return name.strip() or getattr(u, 'username', '') or ''


# section key -> (title, sign)
SECTIONS = [
    ('opening_stock',          'Opening Stock',              '+'),
    ('without_grn',            'GRN (Without PO)',           '+'),
    ('recon_add',              'Reconciliation ADD',         '+'),
    ('manual_ret_rec',         'Manual Return Receive',      '+'),
    ('local_Purchase',         'Local Purchase',             '+'),
    ('stock_transfer_in',      'Stock Transfer IN',          '+'),
    ('sales_return',           'Sales Return (Bill)',        '+'),
    ('delivery_chalan',        'Delivery Chalan',            '-'),
    ('manual_delivery_chalan', 'Manual Delivery Chalan',     '-'),
    ('direct_sales',           'Sales (Bill)',               '-'),
    ('recon_sub',              'Reconciliation SUB',         '-'),
    ('local_Purchase_return',  'Local Purchase Return',      '-'),
    ('grn_return',             'GRN Return',                 '-'),
    ('stock_transfer_out',     'Stock Transfer OUT',         '-'),
]


@login_required
@require_GET
def getItemWiseStockLedgerAPI(request):
    item_id = request.GET.get('item_id')
    from_d = _d(request.GET.get('from_date'))
    to_d = _d(request.GET.get('to_date'))
    store_filter = request.GET.get('store_name')  # "1" = All Store
    store_filter = None if (not store_filter or store_filter == '1') else str(store_filter)

    if not item_id:
        return JsonResponse({'status': False, 'message': 'Item missing'})
    item = items.objects.filter(item_id=item_id).select_related('org_id').first()
    if not item:
        return JsonResponse({'status': False, 'message': 'Item not found'})

    org = item.org_id
    uses_chalan = bool(getattr(org, 'is_delivery_chalan', False)) if org else False

    data = {key: {} for key, _, _ in SECTIONS}
    totals = {key: 0.0 for key, _, _ in SECTIONS}

    def in_range(dt):
        if from_d and (not dt or dt < from_d):
            return False
        if to_d and (not dt or dt > to_d):
            return False
        return True

    def store_ok(store_pk):
        return store_filter is None or str(store_pk) == store_filter

    state = {'before': False, 'opening': 0.0, 'opening_store': {}}
    sign_of = {k: (1 if sg == '+' else -1) for k, _, sg in SECTIONS}

    def add(key, store_obj, row):
        if not row['qty']:
            return
        if from_d and row['date_obj'] and row['date_obj'] < from_d and store_ok(store_obj.pk if store_obj else ''):
            state['before'] = True  # something happened before From: the period is not the full history
            if not to_d or row['date_obj'] <= to_d:
                state['opening'] += sign_of[key] * row['qty']  # balance brought forward to From
                osid = str(store_obj.pk) if store_obj else '0'
                state['opening_store'][osid] = state['opening_store'].get(osid, 0.0) + sign_of[key] * row['qty']
        if not in_range(row['date_obj']) or not store_ok(store_obj.pk if store_obj else ''):
            return
        sid = str(store_obj.pk) if store_obj else '0'
        bucket = data[key].setdefault(sid, {'store_name': _store_name(store_obj) or '-', 'total_qty': 0.0, 'items': []})
        row['store_name'] = bucket['store_name']
        row['date'] = row['date_obj'].strftime('%Y-%m-%d') if row['date_obj'] else ''
        del row['date_obj']
        bucket['total_qty'] += row['qty']
        totals[key] += row['qty']
        row['qty'] = _n(row['qty'])
        row['rate'] = _n(row.get('rate'))
        bucket['items'].append(row)

    def row(date_obj, qty, ref_no, doc_kind, doc_id, party='', sub_ref='', rate=0, note=''):
        return {
            'date_obj': date_obj, 'qty': qty, 'ref_no': ref_no or '-', 'sub_ref': sub_ref or '',
            'party': party or '', 'rate': rate, 'note': note or '',
            'doc_kind': doc_kind, 'doc_id': doc_id, 'item_name': item.item_name,
        }

    # 1. opening stock
    for r in opening_stockdtl.objects.filter(item_id=item, is_approved=True).select_related('store_id', 'op_st_id'):
        doc = r.op_st_id
        add('opening_stock', r.store_id, row(
            _d(r.approved_date) or _d(r.opening_date) or (_d(doc.approved_date) if doc else None),
            _f(r.op_item_qty), doc.op_no if doc else '', 'op', doc.pk if doc else None,
            rate=r.unit_price, note=(doc.remarks if doc else '')))

    # 2. GRN (qty + bonus)
    for r in without_GRNdtl.objects.filter(item_id=item, is_approved=True).select_related('store_id', 'wo_grn_id', 'supplier_id'):
        doc = r.wo_grn_id
        sup = r.supplier_id or (doc.supplier_id if doc else None)
        bonus = _f(getattr(r, 'bonus_qty', 0))
        add('without_grn', r.store_id, row(
            _d(r.approved_date) or _d(r.wo_grn_date), _f(r.wo_grn_qty) + bonus,
            doc.wo_grn_no if doc else '', 'grn', doc.pk if doc else None,
            party=sup.supplier_name if sup else '', sub_ref=('Inv ' + doc.invoice_no) if doc and doc.invoice_no else '',
            rate=r.unit_price, note=('Bonus ' + str(_n(bonus))) if bonus else ''))

    # 3. reconciliation
    for r in item_reconciliationdtl.objects.filter(item_id=item, is_approved=True).select_related('store_id', 'recon_id'):
        doc = r.recon_id
        key = 'recon_add' if (doc and doc.recon_type == 1) else 'recon_sub'
        add(key, r.store_id, row(
            _d(r.approved_date) or _d(r.recondtl_date) or (_d(doc.approved_date) if doc else None),
            _f(r.recon_qty), doc.recon_no if doc else '', 'recon', doc.pk if doc else None,
            rate=r.unit_price, note=(doc.description if doc else '')))

    # 4. manual return receive
    for r in manual_return_receivedtl.objects.filter(item_id=item, is_approved=True).select_related('store_id', 'manu_ret_rec_id', 'manu_ret_rec_id__reg_id'):
        doc = r.manu_ret_rec_id
        add('manual_ret_rec', r.store_id, row(
            _d(r.approved_date) or _d(getattr(r, 'manu_ret_rec_date', None)) or (_d(doc.transaction_date) if doc else None),
            _f(r.manu_ret_rec_qty), doc.manu_ret_rec_no if doc else '', 'mrr', doc.pk if doc else None,
            party=_reg_name(doc.reg_id, doc.cus_clients_name) if doc else '',
            sub_ref=('Inv ' + doc.invoice_no) if doc and doc.invoice_no else '', rate=r.unit_price))

    # 5. delivery chalan (auto always; manual only when approved)
    chalans = (delivery_Chalandtl_list.objects.filter(item_id=item)
               .select_related('deliver_store', 'chalan_id', 'inv_id', 'inv_id__reg_id', 'invdtl_id')
               .prefetch_related('chalan_id__chalan_id2mdeli_info'))
    for r in chalans:
        ch = r.chalan_id
        is_manual = bool(ch and ch.is_manual_chalan)
        if is_manual and not ch.is_approved:
            continue  # draft manual chalan: stock not touched yet
        qty = _f(r.deliver_qty) - _f(r.is_cancel_qty)
        if qty <= 0:
            continue
        if is_manual:
            info = ch.chalan_id2mdeli_info.all()[0] if ch.chalan_id2mdeli_info.all() else None
            party = _reg_name(info.reg_id, info.customer_name) if info else ''
            add('manual_delivery_chalan', r.deliver_store, row(
                _d(r.del_chalan_date) or _d(ch.is_approved_date), qty, 'MCH-' + str(ch.pk), 'chalan', ch.pk,
                party=party, sub_ref=('Order ' + info.order_no) if info and info.order_no else '',
                note=('Cancel ' + str(_n(r.is_cancel_qty))) if _f(r.is_cancel_qty) else ''))
        else:
            inv = r.inv_id
            add('delivery_chalan', r.deliver_store, row(
                _d(r.del_chalan_date), qty, _inv_no(inv), 'inv', inv.pk if inv else None,
                party=_inv_party(inv), sub_ref=('Chalan ' + str(ch.pk)) if ch else '',
                rate=r.invdtl_id.sales_rate if r.invdtl_id else 0,
                note=('Cancel ' + str(_n(r.is_cancel_qty))) if _f(r.is_cancel_qty) else ''))

    # 6. bills: return rows always come back in; sales go out here only without delivery chalan
    for r in invoicedtl_list.objects.filter(item_id=item).select_related('store_id', 'inv_id', 'inv_id__reg_id'):
        inv = r.inv_id
        if r.is_return:
            when = _d(getattr(r, 'ss_created_on', None)) or _d(r.invoice_date)
            add('sales_return', r.store_id, row(
                when, abs(_f(r.qty)), _inv_no(inv), 'inv', inv.pk if inv else None,
                party=_inv_party(inv), rate=r.sales_rate))
        elif not uses_chalan:
            qty = _f(r.qty) - _f(r.is_cancel_qty)
            if qty <= 0:
                continue
            add('direct_sales', r.store_id, row(
                _d(r.invoice_date) or (_d(inv.invoice_date) if inv else None), qty, _inv_no(inv), 'inv',
                inv.pk if inv else None, party=_inv_party(inv), rate=r.sales_rate,
                note=('Cancel ' + str(_n(r.is_cancel_qty))) if _f(r.is_cancel_qty) else ''))

    # 7. local purchase
    for r in local_purchasedtl.objects.filter(item_id=item, is_approved=True).select_related('store_id', 'lp_id', 'lp_id__reg_id'):
        doc = r.lp_id
        add('local_Purchase', r.store_id, row(
            _d(r.approved_date) or _d(r.lp_rec_date), _f(r.lp_rec_qty), doc.lp_no if doc else '', 'lp',
            doc.pk if doc else None, party=_reg_name(doc.reg_id, doc.cus_clients_name) if doc else '',
            sub_ref=('Inv ' + doc.invoice_no) if doc and doc.invoice_no else '', rate=r.unit_price))

    # 8. LP return (returned - cancelled)
    for r in lp_return_details.objects.filter(item_id=item).select_related('store_id', 'lp_id', 'lp_id__reg_id'):
        doc = r.lp_id
        qty = (_f(r.lp_return_qty) if r.is_returned else 0) - (_f(r.is_cancel_qty) if r.is_canceled else 0)
        add('local_Purchase_return', r.store_id, row(
            _d(r.returned_date), qty, doc.lp_no if doc else '', 'lpr', doc.pk if doc else None,
            party=_reg_name(doc.reg_id, doc.cus_clients_name) if doc else '',
            note='Return cancel' if qty < 0 else (r.returned_remarks or '')))

    # 9. GRN return (returned - cancelled)
    for r in grn_return_details.objects.filter(item_id=item).select_related('store_id', 'wo_grn_id', 'supplier_id'):
        doc = r.wo_grn_id
        qty = (_f(r.return_qty) if r.is_returned else 0) - (_f(r.is_cancel_qty) if r.is_canceled else 0)
        add('grn_return', r.store_id, row(
            _d(r.returned_date), qty, doc.wo_grn_no if doc else '', 'grnr', doc.pk if doc else None,
            party=r.supplier_id.supplier_name if r.supplier_id else '', rate=r.unit_price,
            note='Return cancel' if qty < 0 else (r.returned_remarks or '')))

    # 10. stock transfer (IN at to_store, OUT at from_store)
    for r in stock_transfer_listdtl.objects.filter(item_id=item, stock_trans_id__is_approved=True).select_related('from_store', 'to_store', 'stock_trans_id'):
        doc = r.stock_trans_id
        when = _d(r.approved_date) or _d(r.transaction_date)
        qty = _f(r.transfer_qty)
        add('stock_transfer_in', r.to_store, row(
            when, qty, doc.stock_trans_no if doc else '', 'trf', doc.pk if doc else None,
            party='From ' + _store_name(r.from_store)))
        add('stock_transfer_out', r.from_store, row(
            when, qty, doc.stock_trans_no if doc else '', 'trf', doc.pk if doc else None,
            party='To ' + _store_name(r.to_store)))

    # bills of this item that are not (fully) delivered by chalan yet: their stock has not left by the chalan rule
    pending_bills = []
    if uses_chalan:
        delivered = {}
        for c in chalans:
            if c.chalan_id and not c.chalan_id.is_manual_chalan and c.invdtl_id_id:
                delivered[c.invdtl_id_id] = delivered.get(c.invdtl_id_id, 0.0) + _f(c.deliver_qty) - _f(c.is_cancel_qty)
        for r in invoicedtl_list.objects.filter(item_id=item, is_return=False).select_related('store_id', 'inv_id', 'inv_id__reg_id'):
            if r.inv_id and r.inv_id.is_cancel:
                continue
            if not store_ok(r.store_id_id):
                continue
            billed = _f(r.qty) - _f(r.is_cancel_qty)
            done = delivered.get(r.invdtl_id, 0.0)
            left = billed - done
            if billed <= 0 or left <= 0.0001:
                continue
            inv = r.inv_id
            pending_bills.append({
                'date': (_d(r.invoice_date) or _d(inv.invoice_date)).strftime('%Y-%m-%d') if (_d(r.invoice_date) or _d(inv.invoice_date)) else '',
                'ref_no': _inv_no(inv), 'doc_kind': 'inv', 'doc_id': inv.pk, 'party': _inv_party(inv),
                'store_name': _store_name(r.store_id), 'billed': _n(billed), 'delivered': _n(done), 'pending': _n(left),
            })
        pending_bills.sort(key=lambda x: x['date'])

    # sort rows by date inside every store
    for key in data:
        for bucket in data[key].values():
            bucket['items'].sort(key=lambda x: (x['date'], str(x['ref_no'])))
            bucket['total_qty'] = _n(bucket['total_qty'])

    # current in_stock (no date filter)
    snapshot = {}
    grand_in_stock = 0.0
    for r in in_stock.objects.filter(item_id=item).select_related('store_id'):
        if not store_ok(r.store_id_id):
            continue
        snapshot[str(r.store_id_id)] = {'store_name': _store_name(r.store_id), 'total_qty': _n(r.stock_qty)}
        grand_in_stock += _f(r.stock_qty)

    stock_in = sum(totals[k] for k, _, s in SECTIONS if s == '+')
    stock_out = sum(totals[k] for k, _, s in SECTIONS if s == '-')
    grand = stock_in - stock_out
    full_period = not state['before']

    return JsonResponse({
        'status': True,
        'item': {'item_id': item.item_id, 'item_name': item.item_name},
        'uses_delivery_chalan': uses_chalan,
        'sections': [{'key': k, 'title': t, 'sign': s} for k, t, s in SECTIONS],
        'totals': dict({k: _n(v) for k, v in totals.items()}, **{
            'stock_in': _n(stock_in), 'stock_out': _n(stock_out), 'grand_stock': _n(grand),
            'grand_in_stock': _n(grand_in_stock), 'difference': _n(grand - grand_in_stock),
        }),
        'full_period': full_period,
        'opening_qty': _n(state['opening']),
        'opening_by_store': {k: _n(v) for k, v in state['opening_store'].items()},
        'pending_bills': pending_bills,
        'data': data,
        'in_stock': snapshot,
    })


# --------------------------------------------------------------------------- View (whole document)
@login_required
@require_GET
def getItemStockDocViewAPI(request):
    kind = request.GET.get('kind')
    doc_id = request.GET.get('id')
    item_id = str(request.GET.get('item_id') or '')
    if not kind or not doc_id:
        return JsonResponse({'status': False, 'message': 'Document missing'})

    head, lines = [], []

    def line(item_obj, store_obj, qty, rate=0, dis=0, note=''):
        qty_f, rate_f = _f(qty), _f(rate)
        amt = qty_f * rate_f
        amt -= amt * (_f(dis) / 100)
        lines.append({
            'item_name': item_obj.item_name if item_obj else '',
            'is_this_item': bool(item_obj) and str(item_obj.item_id) == item_id,
            'store': _store_name(store_obj), 'qty': _n(qty_f), 'rate': _n(rate_f),
            'dis': _n(dis), 'amount': _n(amt), 'note': note or '',
        })

    try:
        if kind == 'op':
            d = opening_stock.objects.select_related('store_id', 'is_approved_by').get(pk=doc_id)
            title = 'Opening Stock'
            head = [('Opening No', d.op_no), ('Date', d.transaction_date), ('Approved', d.approved_date),
                    ('Approved By', _user(d.is_approved_by)), ('Store', _store_name(d.store_id)), ('Remarks', d.remarks)]
            for r in opening_stockdtl.objects.filter(op_st_id=d).select_related('item_id', 'store_id'):
                line(r.item_id, r.store_id, r.op_item_qty, r.unit_price)
        elif kind in ('grn', 'grnr'):
            d = without_GRN.objects.select_related('supplier_id', 'store_id', 'is_approved_by').get(pk=doc_id)
            title = 'GRN' if kind == 'grn' else 'GRN Return'
            head = [('GRN No', d.wo_grn_no), ('Date', d.transaction_date), ('Invoice No', d.invoice_no),
                    ('Supplier', d.supplier_id.supplier_name if d.supplier_id else ''),
                    ('Type', 'Credit' if d.is_credit else 'Cash'), ('Approved By', _user(d.is_approved_by)), ('Remarks', d.remarks)]
            if kind == 'grn':
                for r in without_GRNdtl.objects.filter(wo_grn_id=d).select_related('item_id', 'store_id'):
                    bonus = _f(getattr(r, 'bonus_qty', 0))
                    line(r.item_id, r.store_id, _f(r.wo_grn_qty), r.unit_price, r.dis_percentage,
                         ('Bonus ' + str(_n(bonus))) if bonus else '')
            else:
                for r in grn_return_details.objects.filter(wo_grn_id=d).select_related('item_id', 'store_id'):
                    q = (_f(r.return_qty) if r.is_returned else 0) - (_f(r.is_cancel_qty) if r.is_canceled else 0)
                    line(r.item_id, r.store_id, q, r.unit_price, r.dis_percentage,
                         ('Returned ' + str(r.returned_date or '')) + (' / cancel' if q < 0 else ''))
        elif kind == 'recon':
            d = item_reconciliation.objects.select_related('store_id', 'is_approved_by').get(pk=doc_id)
            title = 'Stock Reconciliation ' + ('ADD' if d.recon_type == 1 else 'SUB')
            head = [('Recon No', d.recon_no), ('Date', d.recon_date), ('Approved', d.approved_date),
                    ('Approved By', _user(d.is_approved_by)), ('Store', _store_name(d.store_id)), ('Description', d.description)]
            for r in item_reconciliationdtl.objects.filter(recon_id=d).select_related('item_id', 'store_id'):
                line(r.item_id, r.store_id, r.recon_qty, r.unit_price)
        elif kind == 'mrr':
            d = manual_return_receive.objects.select_related('reg_id').get(pk=doc_id)
            title = 'Manual Return Receive'
            head = [('MRR No', d.manu_ret_rec_no), ('Date', d.transaction_date), ('Invoice No', d.invoice_no),
                    ('Client', _reg_name(d.reg_id, d.cus_clients_name)), ('Type', 'Credit' if d.is_credit else 'Cash'), ('Remarks', d.remarks)]
            for r in manual_return_receivedtl.objects.filter(manu_ret_rec_id=d).select_related('item_id', 'store_id'):
                line(r.item_id, r.store_id, r.manu_ret_rec_qty, r.unit_price, getattr(r, 'dis_percentage', 0))
        elif kind in ('lp', 'lpr'):
            d = local_purchase.objects.select_related('reg_id', 'branch_id').get(pk=doc_id)
            title = 'Local Purchase' if kind == 'lp' else 'Local Purchase Return'
            head = [('LP No', d.lp_no), ('Date', d.transaction_date), ('Invoice No', d.invoice_no),
                    ('Client', _reg_name(d.reg_id, d.cus_clients_name)), ('Branch', d.branch_id.branch_name if d.branch_id else ''),
                    ('Type', 'Credit' if d.is_credit else 'Cash'), ('Remarks', d.remarks)]
            if kind == 'lp':
                for r in local_purchasedtl.objects.filter(lp_id=d).select_related('item_id', 'store_id'):
                    line(r.item_id, r.store_id, r.lp_rec_qty, r.unit_price, r.dis_percentage)
            else:
                rates = {r.item_id_id: r for r in local_purchasedtl.objects.filter(lp_id=d)}
                for r in lp_return_details.objects.filter(lp_id=d).select_related('item_id', 'store_id'):
                    q = (_f(r.lp_return_qty) if r.is_returned else 0) - (_f(r.is_cancel_qty) if r.is_canceled else 0)
                    src = rates.get(r.item_id_id)
                    line(r.item_id, r.store_id, q, src.unit_price if src else 0, src.dis_percentage if src else 0,
                         ('Returned ' + str(r.returned_date or '')) + (' / cancel' if q < 0 else ''))
        elif kind == 'trf':
            d = stock_transfer_list.objects.select_related('from_store', 'to_store', 'is_approved_by').get(pk=doc_id)
            title = 'Stock Transfer'
            head = [('Transfer No', d.stock_trans_no), ('Date', d.transaction_date), ('From Store', _store_name(d.from_store)),
                    ('To Store', _store_name(d.to_store)), ('Approved By', _user(d.is_approved_by)), ('Remarks', d.remarks)]
            for r in stock_transfer_listdtl.objects.filter(stock_trans_id=d).select_related('item_id', 'from_store', 'to_store'):
                line(r.item_id, r.from_store, r.transfer_qty, 0, 0, 'To ' + _store_name(r.to_store))
        elif kind == 'chalan':
            d = delivery_Chalan_list.objects.select_related('is_approved_by', 'inv_id').get(pk=doc_id)
            info = d.chalan_id2mdeli_info.first()
            title = 'Manual Delivery Chalan' if d.is_manual_chalan else 'Delivery Chalan'
            head = [('Chalan No', d.pk), ('Date', d.create_date),
                    ('Status', 'Approved' if d.is_approved or not d.is_manual_chalan else 'Draft (not approved)'),
                    ('Approved By', _user(d.is_approved_by)),
                    ('Customer', _reg_name(info.reg_id, info.customer_name) if info else _inv_party(d.inv_id)),
                    ('Mobile', info.mobile_number if info else ''), ('Address', info.address if info else ''),
                    ('Remarks', info.remarks if info else '')]
            for r in delivery_Chalandtl_list.objects.filter(chalan_id=d).select_related('item_id', 'deliver_store'):
                line(r.item_id, r.deliver_store, _f(r.deliver_qty) - _f(r.is_cancel_qty), 0, 0,
                     ('Cancel ' + str(_n(r.is_cancel_qty))) if _f(r.is_cancel_qty) else '')
        elif kind == 'inv':
            d = invoice_list.objects.select_related('reg_id', 'branch_id').get(pk=doc_id)
            title = 'Sales Bill'
            head = [('Invoice No', _inv_no(d)), ('Date', d.invoice_date), ('Customer', _inv_party(d)),
                    ('Mobile', d.mobile_number), ('Branch', d.branch_id.branch_name if d.branch_id else ''),
                    ('Status', 'Cancelled' if d.is_cancel else 'Active'), ('Remarks', d.remarks)]
            for r in invoicedtl_list.objects.filter(inv_id=d).select_related('item_id', 'store_id'):
                note = 'Return' if r.is_return else (('Cancel ' + str(_n(r.is_cancel_qty))) if _f(r.is_cancel_qty) else '')
                line(r.item_id, r.store_id, r.qty, r.sales_rate, 0, note)
        else:
            return JsonResponse({'status': False, 'message': 'Unknown document'})
    except Exception as e:  # not found / bad id
        return JsonResponse({'status': False, 'message': 'Document not found (%s)' % e.__class__.__name__})

    return JsonResponse({
        'status': True,
        'title': title,
        'head': [{'label': k, 'value': (v.strftime('%Y-%m-%d') if isinstance(v, (date, datetime)) else (v if v not in (None, '') else '-'))}
                 for k, v in head],
        'lines': lines,
        'total_qty': _n(sum(_f(x['qty']) for x in lines)),
        'total_amount': _n(sum(_f(x['amount']) for x in lines)),
    })
