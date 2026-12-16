"""
Statistics Dashboard - data builder
===================================

One call returns everything the dashboard needs for one period and one
branch (or all branches of an organization).

Accuracy rules
--------------
* Sales / Cancel / Collection / Refund / Due numbers come from
  collection_report.sales_due_coll.build_sales_due_collection(), the same
  function the Sales-Due-Collection report uses, so the dashboard always
  shows the same numbers as that report for the same dates and branch.
* "Due on end date" per customer and the due aging use the same function
  over the whole history up to the end date, so their total equals the
  report's Closing Due.
* Expense, carrying cost, supplier payment, registered client payment and
  without-invoice collection use the same filters as the Billing Report
  (collection_report/views.py) detail popups.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.db.models import Min, Q, Sum
from django.utils import timezone

from collection_report.sales_due_coll import build_sales_due_collection
from item_pos.models import (carrying_cost_payments, invoice_list, invoicedtl_list, payment_list,
                             rent_others_exps, without_invoice_collection)
from clients_transection.models import paymentsdtls
from local_purchase.models import local_purchasedtl
from G_R_N_with_without.models import without_GRNdtl
from organizations.models import branchslist
from stock_list.models import in_stock

MOBILE_BANK_MODES = {'5', '6', '7', '8'}
BANK_MODES = {'2', '3', '4', '9'}
PAY_MODE_NAMES = {
    '1': 'Cash', '2': 'Cheque', '3': 'Debit Card', '4': 'Credit Card',
    '5': 'bKash', '6': 'Nagad', '7': 'Upay', '8': 'uCash', '9': 'Bank Deposit',
}

SUM_KEYS = ['opening_due', 'bill_count', 'sales_amt', 'discount', 'vat', 'carrying', 'sales',
            'cancel', 'coll_at_sale', 'due_coll', 'prev_due_coll', 'total_coll', 'refund',
            'adjust', 'net_coll', 'new_due', 'prev_due_left', 'closing_due',
            'coll_cash', 'coll_mobile', 'coll_bank']


def _r(x):
    return round(float(x or 0), 2)


def _f(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _pct(cur, prev):
    if not prev:
        return None
    return round((cur - prev) / abs(prev) * 100, 1)


def _days(d_from, d_to):
    d = d_from
    while d <= d_to:
        yield d
        d += timedelta(days=1)


# ---------------------------------------------------------------------------
# buckets: daily for <= 62 days, otherwise monthly
# ---------------------------------------------------------------------------
class Buckets:
    def __init__(self, d_from, d_to):
        self.monthly = (d_to - d_from).days > 62
        self.keys, self.labels = [], []
        if self.monthly:
            y, m = d_from.year, d_from.month
            while (y, m) <= (d_to.year, d_to.month):
                self.keys.append('%04d-%02d' % (y, m))
                self.labels.append(date(y, m, 1).strftime('%b %Y'))
                m += 1
                if m > 12:
                    y, m = y + 1, 1
        else:
            for d in _days(d_from, d_to):
                self.keys.append(d.strftime('%Y-%m-%d'))
                self.labels.append(d.strftime('%d %b'))
        self.index = {k: i for i, k in enumerate(self.keys)}

    def key(self, d):
        if isinstance(d, str):
            d = datetime.strptime(d[:10], '%Y-%m-%d').date()
        return d.strftime('%Y-%m') if self.monthly else d.strftime('%Y-%m-%d')

    def zeros(self):
        return [0.0] * len(self.keys)

    def add(self, arr, d, amt):
        i = self.index.get(self.key(d))
        if i is not None:
            arr[i] += amt


# ---------------------------------------------------------------------------
# sales / due / collection, summed over branches
# ---------------------------------------------------------------------------
def _sdc_multi(org_id, branch_ids, d_from, d_to):
    summary = dict.fromkeys(SUM_KEYS, 0.0)
    results = {}
    for b in branch_ids:
        res = build_sales_due_collection(org_id, b, d_from, d_to)
        results[b] = res
        for k in SUM_KEYS:
            summary[k] += _f(res['summary'].get(k))
    summary = {k: _r(v) for k, v in summary.items()}
    summary['bill_count'] = int(summary['bill_count'])
    return summary, results


def _first_invoice_date(org_id, branch_ids, fallback):
    d = (invoice_list.objects.filter(org_id=org_id, branch_id__in=branch_ids)
         .aggregate(m=Min('invoice_date'))['m'])
    return min(d, fallback) if d else fallback


def _cust_key(name, mobile):
    mobile = (mobile or '').strip()
    name = (name or '').strip()
    if mobile:
        return mobile, name or mobile
    if name:
        return 'n:' + name.lower(), name
    return None, None


# ---------------------------------------------------------------------------
# main builder
# ---------------------------------------------------------------------------
def build_dashboard(org_id, branch_ids, d_from, d_to):
    if d_from > d_to:
        d_from, d_to = d_to, d_from
    span = (d_to - d_from).days + 1
    bk = Buckets(d_from, d_to)

    # ---------------- 1. this period + previous period ----------------
    cur, cur_res = _sdc_multi(org_id, branch_ids, d_from, d_to)
    p_to = d_from - timedelta(days=1)
    p_from = p_to - timedelta(days=span - 1)
    prev, _ = _sdc_multi(org_id, branch_ids, p_from, p_to)

    # ---------------- 2. trend (sales, net collection, due) ----------------
    t_sales, t_coll, t_cancel, t_refund, t_bills = (bk.zeros(), bk.zeros(), bk.zeros(),
                                                    bk.zeros(), bk.zeros())
    t_due = bk.zeros()
    for b, res in cur_res.items():
        by_day = {r['date']: r for r in res['day_rows']}
        running = _f(res['summary']['opening_due'])
        due_at = {}
        for d in _days(d_from, d_to):
            ds = d.strftime('%Y-%m-%d')
            r = by_day.get(ds)
            if r:
                running = _f(r['closing_due'])
                bk.add(t_sales, d, _f(r['sales']))
                bk.add(t_coll, d, _f(r['net_coll']))
                bk.add(t_cancel, d, _f(r['cancel']))
                bk.add(t_refund, d, _f(r['refund']))
                bk.add(t_bills, d, r['bills'])
            due_at[bk.key(d)] = running          # last day of bucket wins
        for k, v in due_at.items():
            t_due[bk.index[k]] += v

    # ---------------- 3. due on end date: per customer + aging ----------------
    first_day = _first_invoice_date(org_id, branch_ids, d_from)
    due_by_cust = {}
    aging = {'0-30': 0.0, '31-60': 0.0, '61-90': 0.0, '90+': 0.0}
    due_bill_count = 0
    for b in branch_ids:
        full = build_sales_due_collection(org_id, b, first_day, d_to)
        for row in full['period_rows']:
            due = _f(row['closing_due'])
            if abs(due) < 0.005:
                continue
            if due > 0:
                due_bill_count += 1
                age = (d_to - datetime.strptime(row['invoice_date'], '%Y-%m-%d').date()).days
                aging['0-30' if age <= 30 else '31-60' if age <= 60 else '61-90' if age <= 90 else '90+'] += due
            key, label = _cust_key(row['customer_name'], row['mobile_number'])
            if not key:
                key, label = '_walkin', 'Walk-in / No name'
            c = due_by_cust.setdefault(key, {'name': label, 'mobile': row['mobile_number'] or '',
                                             'due': 0.0, 'bills': 0, 'oldest': row['invoice_date']})
            c['due'] += due
            c['bills'] += 1
            c['oldest'] = min(c['oldest'], row['invoice_date'])
    top_due = sorted((c for c in due_by_cust.values() if c['due'] >= 0.5),
                     key=lambda c: -c['due'])[:8]
    for c in top_due:
        c['due'] = _r(c['due'])

    # ---------------- 4. top customers (this period's bills) ----------------
    cust = {}
    for res in cur_res.values():
        for row in res['period_rows']:
            key, label = _cust_key(row['customer_name'], row['mobile_number'])
            if not key:
                continue
            c = cust.setdefault(key, {'name': label, 'mobile': row['mobile_number'] or '',
                                      'sales': 0.0, 'bills': 0, 'paid': 0.0, 'due': 0.0})
            c['sales'] += _f(row['net_bill']) - _f(row['cancel'])
            c['bills'] += 1
            c['paid'] += _f(row['coll_at_sale']) + _f(row['due_coll']) - _f(row['refund'])
            c['due'] += _f(row['closing_due'])
    top_customers = sorted(cust.values(), key=lambda c: -c['sales'])[:8]
    for c in top_customers:
        for k in ('sales', 'paid', 'due'):
            c[k] = _r(c[k])

    # ---------------- 5. items, categories, profit, busy hours ----------------
    period_inv = (invoice_list.objects
                  .filter(org_id=org_id, branch_id__in=branch_ids,
                          invoice_date__range=(d_from, d_to))
                  .values('inv_id', 'ss_created_on', 'invoice_date'))
    inv_ids, heat = [], [[0] * 24 for _ in range(7)]       # heat[weekday][hour]
    for inv in period_inv:
        inv_ids.append(inv['inv_id'])
        dt = inv['ss_created_on']
        if dt:
            if timezone.is_aware(dt):
                dt = timezone.localtime(dt)
            heat[dt.weekday()][dt.hour] += 1

    items_agg = defaultdict(lambda: {'name': '', 'qty': 0.0, 'amount': 0.0, 'profit': 0.0, 'uom': ''})
    cat_agg = defaultdict(float)
    revenue = covered_rev = covered_cost = 0.0
    sold_qty = 0.0
    if inv_ids:
        dtl = (invoicedtl_list.objects.filter(inv_id__in=inv_ids)
               .values('item_id', 'item_id__item_name', 'item_name', 'qty', 'is_cancel_qty',
                       'sales_rate', 'purchase_rate', 'item_w_dis', 'gross_dis',
                       'item_id__category_id__category_name', 'item_id__item_uom_id__item_uom_name'))
        for d in dtl.iterator():
            qty = _f(d['qty'])
            net_q = qty - _f(d['is_cancel_qty'])
            if qty <= 0 or net_q <= 0:
                continue
            disc = (_f(d['item_w_dis']) + _f(d['gross_dis'])) * net_q / qty
            line = _f(d['sales_rate']) * net_q - disc
            prate = _f(d['purchase_rate'])
            it = items_agg[d['item_id']]
            it['name'] = d['item_id__item_name'] or d['item_name'] or 'Unknown'
            it['uom'] = d['item_id__item_uom_id__item_uom_name'] or ''
            it['qty'] += net_q
            it['amount'] += line
            cat_agg[d['item_id__category_id__category_name'] or 'Uncategorized'] += line
            revenue += line
            sold_qty += net_q
            if prate > 0:
                covered_rev += line
                covered_cost += prate * net_q
                it['profit'] += line - prate * net_q

    top_items = sorted(items_agg.values(), key=lambda x: -x['amount'])[:10]
    for it in top_items:
        for k in ('qty', 'amount', 'profit'):
            it[k] = _r(it[k])
    cats = sorted(cat_agg.items(), key=lambda kv: -kv[1])
    if len(cats) > 7:
        cats = cats[:6] + [('Others', sum(v for _, v in cats[6:]))]
    gross_profit = covered_rev - covered_cost

    # ---------------- 6. pay-mode split (net of refund) ----------------
    mode_net = defaultdict(float)
    pays = (payment_list.objects
            .filter(inv_id__org_id=org_id, inv_id__branch_id__in=branch_ids,
                    pay_date__lte=d_to, inv_id__invoice_date__lte=d_to,
                    collection_mode__in=['1', '2', '3'])
            .filter(Q(pay_date__gte=d_from) | Q(inv_id__invoice_date__gte=d_from))
            .values('pay_mode', 'collection_mode', 'pay_amt', 'pay_date', 'inv_id__invoice_date'))
    for p in pays.iterator():
        # same rule as the report: a payment dated before its bill counts on the bill date
        bill_day = p['inv_id__invoice_date']
        pay_day = max(p['pay_date'] or bill_day, bill_day)
        if not (d_from <= pay_day <= d_to):
            continue
        amt = _f(p['pay_amt'])
        m = str(p['pay_mode'] or '1').strip()
        mode_net[m] += -amt if str(p['collection_mode']).strip() == '3' else amt
    pay_modes = [{'mode': PAY_MODE_NAMES.get(m, 'Mode ' + m), 'amount': _r(v)}
                 for m, v in sorted(mode_net.items(), key=lambda kv: -kv[1]) if abs(v) >= 0.005]

    # ---------------- 7. purchases ----------------
    t_purchase = bk.zeros()
    purchase_lp = purchase_grn = 0.0
    lp = (local_purchasedtl.objects
          .filter(lp_id__id_org=org_id, lp_id__branch_id__in=branch_ids, lp_id__is_approved=True,
                  lp_id__transaction_date__range=(d_from, d_to))
          .values('lp_rec_qty', 'unit_price', 'dis_percentage', 'lp_id__transaction_date'))
    for r in lp.iterator():
        v = _f(r['lp_rec_qty']) * _f(r['unit_price']) * (1 - _f(r['dis_percentage']) / 100)
        purchase_lp += v
        bk.add(t_purchase, r['lp_id__transaction_date'], v)
    grn = (without_GRNdtl.objects
           .filter(wo_grn_id__id_org=org_id, wo_grn_id__branch_id__in=branch_ids,
                   wo_grn_id__is_approved=True, wo_grn_id__transaction_date__range=(d_from, d_to))
           .values('wo_grn_qty', 'unit_price', 'dis_percentage', 'wo_grn_id__transaction_date'))
    for r in grn.iterator():
        v = _f(r['wo_grn_qty']) * _f(r['unit_price']) * (1 - _f(r['dis_percentage']) / 100)
        purchase_grn += v
        bk.add(t_purchase, r['wo_grn_id__transaction_date'], v)

    # ---------------- 8. expenses + other money in / out ----------------
    t_expense = bk.zeros()
    exp_heads = defaultdict(float)
    exps = (rent_others_exps.objects
            .filter(org_id=org_id, branch_id__in=branch_ids, is_carrying_cost=False,
                    is_canceled=False, other_exps_date__range=(d_from, d_to))
            .values('lookup_id__name', 'other_exps_reason', 'other_exps_amt', 'other_exps_date'))
    expense_total = 0.0
    for e in exps.iterator():
        amt = _f(e['other_exps_amt'])
        expense_total += amt
        # head = Exps. Type (falls back to the reason for old rows without a type)
        exp_heads[(e['lookup_id__name'] or e['other_exps_reason'] or 'Others').strip().title()] += amt
        bk.add(t_expense, e['other_exps_date'], amt)
    heads = sorted(exp_heads.items(), key=lambda kv: -kv[1])
    if len(heads) > 6:
        heads = heads[:5] + [('Others', sum(v for _, v in heads[5:]))]

    carrying_paid = _f(carrying_cost_payments.objects
                       .filter(org_id=org_id, branch_id__in=branch_ids, is_canceled=False,
                               c_cost_date__range=(d_from, d_to))
                       .aggregate(s=Sum('c_cost_amt'))['s'])
    supplier_paid = _f(paymentsdtls.objects
                       .filter(org_id=org_id, branch_id__in=branch_ids, is_supplier_party=True,
                               pay_date__range=(d_from, d_to))
                       .aggregate(s=Sum('pay_amount'))['s'])
    reg_client_coll = _f(paymentsdtls.objects
                         .filter(org_id=org_id, branch_id__in=branch_ids, is_reg_client=True,
                                 pay_date__range=(d_from, d_to))
                         .aggregate(s=Sum('pay_amount'))['s'])
    wo_inv_coll = _f(without_invoice_collection.objects
                     .filter(org_id=org_id, branch_id__in=branch_ids,
                             coll_date__range=(d_from, d_to))
                     .aggregate(s=Sum('collection_amt'))['s'])
    money_in = cur['net_coll'] + reg_client_coll + wo_inv_coll
    money_out = expense_total + carrying_paid + supplier_paid

    # ---------------- 9. stock ----------------
    stock_rows = (in_stock.objects
                  .filter(store_id__branch_id__in=branch_ids)
                  .values('item_id', 'item_id__item_name', 'item_id__re_order_qty',
                          'item_id__purchase_price', 'item_id__item_uom_id__item_uom_name',
                          'store_id__store_name', 'stock_qty'))
    per_item = {}
    store_val = defaultdict(lambda: {'qty': 0.0, 'value': 0.0})
    stock_value = 0.0
    for s in stock_rows.iterator():
        q = _f(s['stock_qty'])
        price = _f(s['item_id__purchase_price'])
        st = store_val[s['store_id__store_name'] or 'Store']
        st['qty'] += q
        if q > 0:
            st['value'] += q * price
            stock_value += q * price
        it = per_item.setdefault(s['item_id'], {
            'name': s['item_id__item_name'] or 'Unknown',
            'uom': s['item_id__item_uom_id__item_uom_name'] or '',
            'reorder': _f(s['item_id__re_order_qty']), 'qty': 0.0})
        it['qty'] += q
    out_of_stock = [i for i in per_item.values() if i['qty'] <= 0]
    low_stock = [i for i in per_item.values() if i['reorder'] > 0 and 0 < i['qty'] <= i['reorder']]
    alerts = sorted(out_of_stock, key=lambda i: i['qty'])[:6] + \
        sorted(low_stock, key=lambda i: i['qty'] / i['reorder'])[:6]
    alerts = [{'name': i['name'], 'uom': i['uom'], 'qty': _r(i['qty']), 'reorder': _r(i['reorder']),
               'level': 'out' if i['qty'] <= 0 else 'low'} for i in alerts][:10]

    # ---------------- 10. branch comparison ----------------
    branch_cmp = []
    if len(branch_ids) > 1:
        names = dict(branchslist.objects.filter(branch_id__in=branch_ids)
                     .values_list('branch_id', 'branch_name'))
        for b, res in cur_res.items():
            s = res['summary']
            branch_cmp.append({'branch': names.get(int(b), str(b)), 'sales': _r(s['sales']),
                               'net_coll': _r(s['net_coll']), 'due': _r(s['closing_due']),
                               'bills': s['bill_count']})
        branch_cmp.sort(key=lambda r: -r['sales'])

    # ---------------- 11. KPIs ----------------
    net_sales = cur['sales'] - cur['cancel']
    prev_net_sales = prev['sales'] - prev['cancel']
    avg_bill = cur['sales'] / cur['bill_count'] if cur['bill_count'] else 0
    prev_avg = prev['sales'] / prev['bill_count'] if prev['bill_count'] else 0
    best_i = max(range(len(t_sales)), key=lambda i: t_sales[i]) if t_sales and max(t_sales) > 0 else None

    return {
        'range': {'from': d_from.strftime('%Y-%m-%d'), 'to': d_to.strftime('%Y-%m-%d'),
                  'days': span, 'monthly': bk.monthly,
                  'prev_from': p_from.strftime('%Y-%m-%d'), 'prev_to': p_to.strftime('%Y-%m-%d')},
        'summary': cur,
        'kpi': {
            'sales': cur['sales'], 'sales_chg': _pct(cur['sales'], prev['sales']),
            'net_sales': _r(net_sales), 'net_sales_chg': _pct(net_sales, prev_net_sales),
            'cancel': cur['cancel'], 'discount': cur['discount'], 'vat': cur['vat'],
            'bills': cur['bill_count'], 'bills_chg': _pct(cur['bill_count'], prev['bill_count']),
            'avg_bill': _r(avg_bill), 'avg_bill_chg': _pct(avg_bill, prev_avg),
            'net_coll': cur['net_coll'], 'net_coll_chg': _pct(cur['net_coll'], prev['net_coll']),
            'total_coll': cur['total_coll'], 'refund': cur['refund'], 'adjust': cur['adjust'],
            'coll_at_sale': cur['coll_at_sale'], 'due_coll': cur['due_coll'],
            'prev_due_coll': cur['prev_due_coll'],
            'opening_due': cur['opening_due'], 'closing_due': cur['closing_due'],
            'new_due': cur['new_due'], 'prev_due_left': cur['prev_due_left'],
            'due_chg': _r(cur['closing_due'] - cur['opening_due']),
            'coll_rate': round(cur['net_coll'] / net_sales * 100, 1) if net_sales > 0 else None,
            'gross_profit': _r(gross_profit),
            'margin': round(gross_profit / covered_rev * 100, 1) if covered_rev > 0 else None,
            'profit_coverage': round(covered_rev / revenue * 100, 1) if revenue > 0 else None,
            'sold_qty': _r(sold_qty),
            'best_day': ({'label': bk.labels[best_i], 'sales': _r(t_sales[best_i])}
                         if best_i is not None else None),
        },
        'prev': {'sales': prev['sales'], 'net_coll': prev['net_coll'], 'bills': prev['bill_count']},
        'trend': {'labels': bk.labels, 'sales': [_r(x) for x in t_sales],
                  'net_coll': [_r(x) for x in t_coll], 'due': [_r(x) for x in t_due],
                  'cancel': [_r(x) for x in t_cancel], 'refund': [_r(x) for x in t_refund],
                  'bills': [int(x) for x in t_bills],
                  'purchase': [_r(x) for x in t_purchase], 'expense': [_r(x) for x in t_expense]},
        'collection_mix': {'coll_at_sale': cur['coll_at_sale'], 'due_coll': cur['due_coll'],
                           'prev_due_coll': cur['prev_due_coll'], 'refund': cur['refund']},
        'pay_kind': {'cash': cur['coll_cash'], 'mobile': cur['coll_mobile'], 'bank': cur['coll_bank']},
        'pay_modes': pay_modes,
        'heatmap': heat,
        'top_items': top_items,
        'categories': [{'name': n, 'amount': _r(v)} for n, v in cats],
        'top_customers': top_customers,
        'top_due': top_due,
        'aging': {k: _r(v) for k, v in aging.items()},
        'due_bill_count': due_bill_count,
        'purchase': {'lp': _r(purchase_lp), 'grn': _r(purchase_grn),
                     'total': _r(purchase_lp + purchase_grn)},
        'expense': {'total': _r(expense_total),
                    'heads': [{'name': n, 'amount': _r(v)} for n, v in heads]},
        'cash_flow': {
            'in': [{'name': 'Invoice net collection', 'amount': cur['net_coll']},
                   {'name': 'Reg. client payment', 'amount': _r(reg_client_coll)},
                   {'name': 'Without-invoice collection', 'amount': _r(wo_inv_coll)}],
            'out': [{'name': 'Other expenses', 'amount': _r(expense_total)},
                    {'name': 'Carrying cost paid', 'amount': _r(carrying_paid)},
                    {'name': 'Supplier payment', 'amount': _r(supplier_paid)}],
            'total_in': _r(money_in), 'total_out': _r(money_out),
            'net': _r(money_in - money_out),
        },
        'stock': {
            'value': _r(stock_value), 'items': len(per_item),
            'in_stock_items': sum(1 for i in per_item.values() if i['qty'] > 0),
            'out_count': len(out_of_stock), 'low_count': len(low_stock),
            'stores': [{'name': n, 'qty': _r(v['qty']), 'value': _r(v['value'])}
                       for n, v in sorted(store_val.items(), key=lambda kv: -kv[1]['value'])],
            'alerts': alerts,
        },
        'branches': branch_cmp,
    }
