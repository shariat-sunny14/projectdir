"""
Sales / Due / Collection report  (one period, one branch)
=========================================================

Why the old report could not match:
    a due collection is received on a LATER day than the bill. Filtering the
    invoices by invoice_date and then summing their payments either misses the
    collections of old bills (taken today) or counts collections that happened
    outside the period.

How this report works:
    Every money event of a bill is placed on ITS OWN date:

        bill (sale)            -> invoice_date
        item cancel            -> the day the cancel was saved (detail row's ss_modified_on, Dhaka time)
        carrying cost refund   -> other_exps_date of the minus carrying row
        collection / due coll. -> pay_date   (collection_mode 1 / 2)
        adjust                 -> pay_date   (collection_mode 4)
        refund                 -> pay_date   (collection_mode 3, gives due back)

    For the period [d_from, d_to]:

        Opening Due  = everything of the bills dated BEFORE d_from, up to d_from - 1
        + Sales      = net bill of the bills dated inside the period
        - Cancel / Return inside the period (any bill)
        - Collection inside the period, split by the bill's date:
              * Collection at sale   - this period's bills, collection_mode 1
              * Due collection       - this period's bills, collection_mode 2
              * Previous due coll.   - bills dated before the period
        - Adjust inside the period
        + Refund inside the period
        = Closing Due  (equal to the due of every bill as on d_to)

    Net collection (collection + due collection - refund) is exactly what the
    Collection Report shows for the same dates and branch.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.utils import timezone

from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps

MOBILE_BANK_MODES = {'5', '6', '7', '8'}
BANK_MODES = {'2', '3', '4', '9'}


def _r(x):
    return round(float(x or 0), 2)


def _local_date(dt, fallback):
    """DateTime (UTC when USE_TZ) -> Dhaka date. Falls back to the bill date."""
    if not dt:
        return fallback
    if isinstance(dt, datetime):
        if timezone.is_aware(dt):
            dt = timezone.localtime(dt)
        return dt.date()
    return dt


def _pay_kind(mode):
    mode = str(mode or '').strip()
    if mode in MOBILE_BANK_MODES:
        return 'mobile'
    if mode in BANK_MODES:
        return 'bank'
    return 'cash'


def _blank_row():
    return {
        'opening_due': 0.0,
        'sales_amt': 0.0, 'discount': 0.0, 'vat': 0.0, 'carrying': 0.0, 'net_bill': 0.0,
        'cancel': 0.0,
        'coll_at_sale': 0.0, 'due_coll': 0.0, 'prev_due_coll': 0.0,
        'adjust': 0.0, 'refund': 0.0,
        'closing_due': 0.0,
        'active': False,      # had any event inside the period
    }


def build_sales_due_collection(org_id, branch_id, d_from, d_to):
    if isinstance(d_from, str):
        d_from = datetime.strptime(d_from, '%Y-%m-%d').date()
    if isinstance(d_to, str):
        d_to = datetime.strptime(d_to, '%Y-%m-%d').date()
    if d_from > d_to:
        d_from, d_to = d_to, d_from

    # ---------------- 1. bills of the branch up to the end date ----------------
    inv_rows = list(
        invoice_list.objects
        .filter(org_id=org_id, branch_id=branch_id, invoice_date__lte=d_to)
        .values('inv_id', 'inv_no', 'invoice_date', 'customer_name', 'mobile_number', 'is_cancel')
    )
    invoices = {r['inv_id']: r for r in inv_rows}
    inv_ids = list(invoices.keys())

    rows = defaultdict(_blank_row)
    # day-wise lines (only for days inside the period)
    days = defaultdict(lambda: {
        'sales': 0.0, 'cancel': 0.0, 'coll_at_sale': 0.0, 'due_coll': 0.0,
        'prev_due_coll': 0.0, 'adjust': 0.0, 'refund': 0.0, 'bills': 0,
    })
    pay_mode_split = {
        'cash': {'coll': 0.0, 'refund': 0.0},
        'mobile': {'coll': 0.0, 'refund': 0.0},
        'bank': {'coll': 0.0, 'refund': 0.0},
    }

    def in_period(d):
        return d_from <= d <= d_to

    def inv_date(inv_id):
        return invoices[inv_id]['invoice_date']

    def is_period_bill(inv_id):
        return in_period(inv_date(inv_id))

    def add_bill_effect(inv_id, d, amount, kind):
        """amount > 0 raises the due. kind: 'bill' or 'cancel'."""
        row = rows[inv_id]
        if d < d_from:
            row['opening_due'] += amount
        elif d <= d_to:
            row['active'] = True
            if kind == 'cancel':
                row['cancel'] += -amount
                days[d]['cancel'] += -amount

    if inv_ids:
        # ---------------- 2. bill amount + item cancels ----------------
        dtl_qs = (
            invoicedtl_list.objects
            .filter(inv_id__in=inv_ids)
            .values('inv_id', 'qty', 'sales_rate', 'item_w_dis', 'gross_dis', 'gross_vat_tax',
                    'is_cancel_qty', 'ss_modified_on')
        )
        for d in dtl_qs.iterator():
            inv_id = d['inv_id']
            bill_day = inv_date(inv_id)
            qty = float(d['qty'] or 0)
            rate = float(d['sales_rate'] or 0)
            iwd = float(d['item_w_dis'] or 0)
            gd = float(d['gross_dis'] or 0)
            vat = float(d['gross_vat_tax'] or 0)
            cqty = float(d['is_cancel_qty'] or 0)

            row = rows[inv_id]
            line_sales = rate * qty
            row['sales_amt'] += line_sales
            row['discount'] += iwd + gd
            row['vat'] += vat
            line_bill = line_sales + vat - (iwd + gd)
            row['net_bill'] += line_bill
            add_bill_effect(inv_id, bill_day, line_bill, 'bill')

            if cqty and qty:
                frac = cqty / qty
                cancel_amt = rate * cqty + vat * frac - (iwd + gd) * frac
                cancel_day = max(_local_date(d['ss_modified_on'], bill_day), bill_day)
                add_bill_effect(inv_id, cancel_day, -cancel_amt, 'cancel')

        # ---------------- 3. buyer carrying cost ----------------
        cc_qs = (
            rent_others_exps.objects
            .filter(inv_id__in=inv_ids, is_buyer=True, is_carrying_cost=True)
            .values('inv_id', 'other_exps_amt', 'other_exps_date')
        )
        for c in cc_qs.iterator():
            inv_id = c['inv_id']
            bill_day = inv_date(inv_id)
            amt = float(c['other_exps_amt'] or 0)
            c_day = max(c['other_exps_date'] or bill_day, bill_day)
            if amt >= 0 or c_day == bill_day:
                # part of the bill
                rows[inv_id]['carrying'] += amt
                rows[inv_id]['net_bill'] += amt
                add_bill_effect(inv_id, bill_day, amt, 'bill')
            else:
                # carrying cost refunded on a later day: lowers the due like a cancel
                add_bill_effect(inv_id, c_day, amt, 'cancel')

        # ---------------- 4. payments ----------------
        pay_qs = (
            payment_list.objects
            .filter(inv_id__in=inv_ids, pay_date__lte=d_to)
            .values('inv_id', 'pay_date', 'collection_mode', 'pay_mode', 'pay_amt')
        )
        for p in pay_qs.iterator():
            inv_id = p['inv_id']
            mode = str(p['collection_mode'] or '').strip()
            if mode not in ('1', '2', '3', '4'):
                continue   # 5 = reward refund adjustment: not cash, not part of the due
            amt = float(p['pay_amt'] or 0)
            bill_day = inv_date(inv_id)
            pay_day = max(p['pay_date'] or bill_day, bill_day)
            row = rows[inv_id]
            due_effect = amt if mode == '3' else -amt

            if pay_day < d_from:
                row['opening_due'] += due_effect
                continue

            row['active'] = True
            day = days[pay_day]
            kind = _pay_kind(p['pay_mode'])
            if mode == '3':
                row['refund'] += amt
                day['refund'] += amt
                pay_mode_split[kind]['refund'] += amt
            elif mode == '4':
                row['adjust'] += amt
                day['adjust'] += amt
            else:
                pay_mode_split[kind]['coll'] += amt
                if is_period_bill(inv_id):
                    if mode == '1':
                        row['coll_at_sale'] += amt
                        day['coll_at_sale'] += amt
                    else:
                        row['due_coll'] += amt
                        day['due_coll'] += amt
                else:
                    row['prev_due_coll'] += amt
                    day['prev_due_coll'] += amt

    # ---------------- 5. close every bill ----------------
    period_rows, prev_rows = [], []
    untouched_prev_due = 0.0
    untouched_prev_count = 0

    tot_keys = ['opening_due', 'sales_amt', 'discount', 'vat', 'carrying', 'net_bill', 'cancel',
                'coll_at_sale', 'due_coll', 'prev_due_coll', 'adjust', 'refund', 'closing_due']
    sec_a = dict.fromkeys(tot_keys, 0.0)
    sec_b = dict.fromkeys(tot_keys, 0.0)

    for inv_id, inv in invoices.items():
        row = rows[inv_id]
        period_bill = in_period(inv['invoice_date'])
        if period_bill:
            row['active'] = True
            days[inv['invoice_date']]['sales'] += row['net_bill']
            days[inv['invoice_date']]['bills'] += 1
        else:
            # old bill: its bill amount is inside opening due, not in this period's sales
            row['sales_amt'] = row['discount'] = row['vat'] = row['carrying'] = 0.0
            row['net_bill'] = 0.0

        row['closing_due'] = (row['opening_due'] + row['net_bill'] - row['cancel']
                              - row['coll_at_sale'] - row['due_coll'] - row['prev_due_coll']
                              - row['adjust'] + row['refund'])

        if not period_bill and not row['active']:
            untouched_prev_due += row['closing_due']
            if abs(row['closing_due']) >= 0.005:
                untouched_prev_count += 1
            continue

        out = {k: _r(row[k]) for k in tot_keys}
        out.update({
            'inv_id': inv_id,
            'inv_no': inv['inv_no'] or str(inv_id),
            'invoice_date': inv['invoice_date'].strftime('%Y-%m-%d'),
            'customer_name': inv['customer_name'] or '',
            'mobile_number': inv['mobile_number'] or '',
            'is_cancel': bool(inv['is_cancel']),
            'total_coll': _r(row['coll_at_sale'] + row['due_coll'] + row['prev_due_coll']),
        })
        target, sec = (period_rows, sec_a) if period_bill else (prev_rows, sec_b)
        target.append(out)
        for k in tot_keys:
            sec[k] += row[k]

    period_rows.sort(key=lambda r: (r['invoice_date'], r['inv_id']))
    prev_rows.sort(key=lambda r: (r['invoice_date'], r['inv_id']))
    sec_a = {k: _r(v) for k, v in sec_a.items()}
    sec_b = {k: _r(v) for k, v in sec_b.items()}
    sec_a['total_coll'] = _r(sec_a['coll_at_sale'] + sec_a['due_coll'])
    sec_b['total_coll'] = _r(sec_b['prev_due_coll'])

    # ---------------- 6. summary ----------------
    opening_due = sec_b['opening_due'] + untouched_prev_due
    sales = sec_a['net_bill']
    cancel = sec_a['cancel'] + sec_b['cancel']
    coll_at_sale = sec_a['coll_at_sale']
    due_coll = sec_a['due_coll']
    prev_due_coll = sec_b['prev_due_coll']
    total_coll = coll_at_sale + due_coll + prev_due_coll
    refund = sec_a['refund'] + sec_b['refund']
    adjust = sec_a['adjust'] + sec_b['adjust']
    net_coll = total_coll - refund
    closing_due = opening_due + sales - cancel - total_coll - adjust + refund
    closing_check = sec_a['closing_due'] + sec_b['closing_due'] + untouched_prev_due

    summary = {
        'opening_due': _r(opening_due),
        'bill_count': len(period_rows),
        'sales_amt': sec_a['sales_amt'],
        'discount': sec_a['discount'],
        'vat': sec_a['vat'],
        'carrying': sec_a['carrying'],
        'sales': _r(sales),
        'cancel': _r(cancel),
        'cancel_this_period': sec_a['cancel'],
        'cancel_prev': sec_b['cancel'],
        'coll_at_sale': _r(coll_at_sale),
        'due_coll': _r(due_coll),
        'prev_due_coll': _r(prev_due_coll),
        'total_coll': _r(total_coll),
        'refund': _r(refund),
        'refund_this_period': sec_a['refund'],
        'refund_prev': sec_b['refund'],
        'adjust': _r(adjust),
        'net_coll': _r(net_coll),
        # due created by this period's sales (still unpaid on the end date)
        'new_due': sec_a['closing_due'],
        # old dues left on the end date
        'prev_due_left': _r(sec_b['closing_due'] + untouched_prev_due),
        'closing_due': _r(closing_due),
        'closing_check_diff': _r(closing_due - closing_check),
        'untouched_prev_due': _r(untouched_prev_due),
        'untouched_prev_count': untouched_prev_count,
        'coll_cash': _r(pay_mode_split['cash']['coll'] - pay_mode_split['cash']['refund']),
        'coll_mobile': _r(pay_mode_split['mobile']['coll'] - pay_mode_split['mobile']['refund']),
        'coll_bank': _r(pay_mode_split['bank']['coll'] - pay_mode_split['bank']['refund']),
    }

    # ---------------- 7. day-wise lines with running due ----------------
    day_rows = []
    running = opening_due
    d = d_from
    while d <= d_to:
        if d in days:
            x = days[d]
            coll = x['coll_at_sale'] + x['due_coll'] + x['prev_due_coll']
            running += x['sales'] - x['cancel'] - coll - x['adjust'] + x['refund']
            day_rows.append({
                'date': d.strftime('%Y-%m-%d'),
                'bills': x['bills'],
                'sales': _r(x['sales']),
                'cancel': _r(x['cancel']),
                'coll_at_sale': _r(x['coll_at_sale']),
                'due_coll': _r(x['due_coll']),
                'prev_due_coll': _r(x['prev_due_coll']),
                'total_coll': _r(coll),
                'refund': _r(x['refund']),
                'adjust': _r(x['adjust']),
                'net_coll': _r(coll - x['refund']),
                'closing_due': _r(running),
            })
        d += timedelta(days=1)

    return {
        'summary': summary,
        'period_rows': period_rows,
        'period_total': sec_a,
        'prev_rows': prev_rows,
        'prev_total': sec_b,
        'day_rows': day_rows,
        'due_from': d_from.strftime('%Y-%m-%d'),
        'due_to': d_to.strftime('%Y-%m-%d'),
    }
