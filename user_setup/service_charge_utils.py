"""
Service charge helpers (partial payment aware).

One serviceChargePayment row = one payment (full or partial) for one month.
A month can have several rows (installments). A month is "fully paid" when the
sum of its service_payment reaches its service_amt.
"""
from collections import OrderedDict

MONTHS_LIST = [
    'january', 'february', 'march', 'april', 'may', 'june',
    'july', 'august', 'september', 'october', 'november', 'december'
]

STATUS_PAID = 'paid'
STATUS_PARTIAL = 'partial'
STATUS_DUE = 'due'


def to_int(value, default=0):
    try:
        if value is None or value == '':
            return default
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def norm_month(value):
    return (value or '').strip().lower()


def row_paid_amount(row):
    """Old rows always stored service_payment == service_amt. If payment is
    empty, treat the row as fully paid so existing data stays the same."""
    if row.service_payment is not None:
        return to_int(row.service_payment)
    return to_int(row.service_amt)


def month_status(amt, paid, has_rows=False):
    amt = to_int(amt)
    paid = to_int(paid)
    if amt <= 0:
        return STATUS_PAID if has_rows else STATUS_DUE
    if paid >= amt:
        return STATUS_PAID
    if paid > 0:
        return STATUS_PARTIAL
    return STATUS_DUE


def build_ledger(rows, default_amt=0):
    """
    rows: iterable/queryset of serviceChargePayment.
    Returns {(org_id, year:int, month:str): entry}
    entry = {amt, paid, approved_paid, counted_paid, rows, approved_rows, due, status}
      counted_paid = payments that are approved OR passing (used by login check)
    """
    ledger = {}
    for r in rows:
        month = norm_month(r.service_month)
        year = to_int(r.service_year, None)
        if not month or year is None:
            continue
        key = (r.org_id_id, year, month)
        e = ledger.get(key)
        if e is None:
            e = ledger[key] = {
                'amt': 0, 'paid': 0, 'approved_paid': 0, 'counted_paid': 0,
                'rows': 0, 'approved_rows': 0,
            }
        e['amt'] = max(e['amt'], to_int(r.service_amt))
        paid = row_paid_amount(r)
        e['paid'] += paid
        e['rows'] += 1
        if r.is_approved:
            e['approved_paid'] += paid
            e['approved_rows'] += 1
        if r.is_approved or r.is_passing:
            e['counted_paid'] += paid

    for e in ledger.values():
        if e['amt'] <= 0:
            e['amt'] = to_int(default_amt)
        e['due'] = max(e['amt'] - e['paid'], 0)
        e['status'] = month_status(e['amt'], e['paid'], e['rows'] > 0)
    return ledger


def covered_months(rows, default_amt=0, field='counted_paid'):
    """Set of (year, month) that are fully covered.
    field: 'counted_paid' (approved or passing), 'approved_paid' or 'paid'."""
    ledger = build_ledger(rows, default_amt)
    out = set()
    for (_org, year, month), e in ledger.items():
        amt = e['amt']
        if e['rows'] and (amt <= 0 or e[field] >= amt):
            out.add((year, month))
    return out


def month_due_map(rows, default_amt=0, field='approved_paid'):
    """{(year, month): remaining_due} using the chosen paid field."""
    ledger = build_ledger(rows, default_amt)
    out = {}
    for (_org, year, month), e in ledger.items():
        out[(year, month)] = max(e['amt'] - e[field], 0)
    return out


def year_month_status(rows, year, default_amt=0):
    """OrderedDict month -> {amt, paid, approved_paid, due, status, rows} for one org/year."""
    ledger = build_ledger(rows, default_amt)
    by_month = {m: e for (_o, y, m), e in ledger.items() if y == to_int(year)}
    out = OrderedDict()
    for m in MONTHS_LIST:
        e = by_month.get(m)
        if e:
            out[m] = {
                'amt': e['amt'], 'paid': e['paid'], 'approved_paid': e['approved_paid'],
                'due': e['due'], 'status': e['status'], 'rows': e['rows'],
                'approved_rows': e['approved_rows'],
            }
        else:
            amt = to_int(default_amt)
            out[m] = {
                'amt': amt, 'paid': 0, 'approved_paid': 0, 'due': amt,
                'status': STATUS_DUE, 'rows': 0, 'approved_rows': 0,
            }
    return out
