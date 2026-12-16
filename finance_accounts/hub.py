"""Data for the report hub (Accounts > Reports). Every report is built from the same projected postings as the ledger,
so the figures always agree with the trial balance."""
from collections import defaultdict, OrderedDict
from datetime import timedelta

from . import reports as R
from .models import GlAccount, DayBook, CashSession
from .posting import ZERO, SRC_LABEL

# (group title, [(slug, title, code, one-line purpose)])
REPORTS = [
    ('Daily cash and bank', [
        ('daily-close', 'Daily Close Pack', 'RPT-D01', 'One day on one page: money in every cash / bKash / bank account, what was collected, spent and paid.'),
        ('cash-book', 'Cash Book', 'RPT-D02', 'Every taka that came into or went out of the cash drawer, with the running balance.'),
        ('session-variance', 'Cash Session / Closing Variance', 'RPT-D03', 'Each counter and each day close: what should have been there, what was counted, the difference.'),
        ('noncash', 'bKash / Card Verification', 'RPT-D04', 'bKash, Nagad, card and cheque payments and whether each one was checked with the statement.'),
        ('account-collection', 'Account-wise Collection & Payment', 'RPT-D06', 'Money in and out of each bank and mobile banking account (bKash / Nagad ...): billing collection, supplier / client payments, expenses, salary and loans. Entries with no account are shown as Others.'),
        ('after-close', 'After Day Close Journal', 'RPT-D05', "Entries made after the branch's Day Close, by user: every journal line and the totals by account. Their cash is in 'Cash after Day Close', not in the drawer."),
    ]),
    ('Customers and suppliers', [
        ('customer-dues', 'Customer Dues', 'RPT-P01', 'How much each customer still owes.'),
        ('supplier-dues', 'Supplier Dues', 'RPT-P02', 'How much we still owe each supplier.'),
        ('party-ledger', 'Party Statement', 'RPT-P03', 'All bills, payments and returns of one customer or supplier with the running balance.'),
    ]),
    ('Profit and expenses', [
        ('profit-loss', 'Profit & Loss', 'RPT-A01', 'Sales, cost of goods, expenses and the profit of the period.'),
        ('expenses', 'Expense Register', 'RPT-A02', 'Every expense of the period, by head.'),
        ('balance-sheet', 'Balance Sheet', 'RPT-A03', 'What the business owns and owes on a date.'),
    ]),
    ('For the accountant', [
        ('trial-balance', 'Trial Balance', 'RPT-X01', 'All accounts with debit and credit totals. Both sides must match.'),
        ('ledger', 'Account Ledger', 'RPT-X02', 'Every entry of one account with the running balance.'),
        ('day-book', 'Day Book (journal)', 'RPT-X03', 'Every entry of the period in debit / credit form.'),
    ]),
]
REPORT_INFO = {slug: dict(slug=slug, title=t, code=c, about=a, group=g) for g, items in REPORTS for slug, t, c, a in items}
OLD_SLUG = {'parties': 'customer-dues'}


def _descendants(accts, root):
    kids = defaultdict(list)
    for a in accts:
        if a.parent_id:
            kids[a.parent_id].append(a)
    out, stack = [], [root]
    while stack:
        x = stack.pop()
        for k in kids.get(x.pk, []):
            out.append(k)
            stack.append(k)
    return out


def money_accounts(bk):
    """Leaf accounts under 'Cash & cash equivalents' (cash, cheques, card, wallets, banks, transit)."""
    accts = bk.accounts()
    root = next((a for a in accts if a.code == '1100'), None)
    if not root:
        return []
    return sorted([a for a in _descendants(accts, root) if not a.is_group], key=lambda a: a.code)


def expense_accounts(bk):
    return [a for a in bk.accounts() if a.nature == GlAccount.EXPENSE and not a.is_group and a.system_key not in ('cogs',)]


MODE_BY_KEY = {'cash': 'Cash', 'cheque': 'Cheque', 'card': 'Card', 'mfs.bkash': 'bKash', 'mfs.nagad': 'Nagad', 'mfs.upay': 'Upay',
               'mfs.ucash': 'uCash', 'mfs.other': 'Mobile wallet', 'transit': 'Cash in transit'}


def nice(a):
    """Short everyday name of a money account (Cash, bKash, Card, the bank's own name)."""
    return MODE_BY_KEY.get(a.system_key or '', a.name)


def _docs(rows):
    d = defaultdict(list)
    for p, a in rows:
        d[(p.src, str(p.ref))].append((p, a))
    return d


def money_by_account(bk, d_from, d_to):
    accts = money_accounts(bk)
    ids = {a.pk for a in accts}
    opening = bk.sums(None, d_from - timedelta(days=1))
    rec, paid = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for p, a in bk.rows:
        if a.pk in ids and d_from <= p.date <= d_to:
            if p.amount > 0:
                rec[a.pk] += p.amount
            else:
                paid[a.pk] -= p.amount
    rows, tot = [], dict(opening=ZERO, received=ZERO, paid=ZERO, closing=ZERO)
    for a in accts:
        o = opening.get(a.pk, ZERO)
        r, pd = rec[a.pk], paid[a.pk]
        if not (o or r or pd) and a.system_key not in ('cash',):
            continue
        row = dict(acct=a, name=nice(a), kind=_kind(a), opening=o, received=r, paid=pd, closing=o + r - pd)
        rows.append(row)
        for k in tot:
            tot[k] += row[k]
    return rows, tot


def _kind(a):
    k = a.system_key or ''
    if k == 'cash':
        return 'Cash'
    if k.startswith('mfs'):
        return 'Mobile wallet'
    if k.startswith('bank'):
        return 'Bank'
    if k == 'card':
        return 'Card'
    if k == 'cheque':
        return 'Cheque'
    if k == 'transit':
        return 'In transit'
    return 'Other'


def daily_close(bk, d):
    mrows, mtot = money_by_account(bk, d, d)
    money_ids = {r['acct'].pk for r in mrows} | {a.pk for a in money_accounts(bk)}
    exp_ids = {a.pk for a in expense_accounts(bk)}
    day_rows = [(p, a) for p, a in bk.rows if p.date == d]
    docs = _docs(day_rows)
    # collections by mode: money coming in from bills and collections
    by_mode = OrderedDict()
    for p, a in day_rows:
        if a.pk in money_ids and p.amount > 0 and p.src in ('PAY', 'WOCOLL'):
            m = by_mode.setdefault(nice(a), dict(mode=nice(a), n=0, amount=ZERO))
            m['n'] += 1
            m['amount'] += p.amount
    # expenses with the account they were paid from
    expenses, exp_docs = [], set()
    for (src, ref), lines in docs.items():
        exp_lines = [(p, a) for p, a in lines if a.pk in exp_ids and p.amount > 0 and src not in ('SALE', 'SALE_CANCEL', 'CARRY_REFUND', 'STOCK_RECON', 'DAY_DIFF')]
        if not exp_lines:
            continue
        paid_from = ', '.join(sorted({nice(a) for p, a in lines if a.pk in money_ids and p.amount < 0})) or 'Not paid yet'
        for p, a in exp_lines:
            expenses.append(dict(ref=ref, src=SRC_LABEL.get(src, src), head=a.name, detail=p.narration, paid_from=paid_from, amount=p.amount))
            exp_docs.add((src, ref))
    # other money going out (supplier payments, refunds, deposits ...)
    other_out = OrderedDict()
    for (src, ref), lines in docs.items():
        if (src, ref) in exp_docs:
            continue
        for p, a in lines:
            if a.pk in money_ids and p.amount < 0:
                if src == 'BANK' and any(x.pk in money_ids and q.amount > 0 for q, x in lines):
                    continue  # moving money between own accounts is not money going out
                what = 'Refund to customer' if src in ('PAY', 'WOCOLL') else SRC_LABEL.get(src, src)
                g = other_out.setdefault(what, dict(what=what, n=0, amount=ZERO))
                g['n'] += 1
                g['amount'] -= p.amount
    # sales of the day
    sales = gross = disc = ret = ZERO
    bills = set()
    for p, a in day_rows:
        k = a.system_key
        if k == 'sales':
            gross -= p.amount
            if p.src == 'SALE':
                bills.add(p.ref)
        elif k == 'sales.discount':
            disc += p.amount
        elif k == 'sales.return':
            ret += p.amount
    sales = gross - disc - ret
    collected = sum((m['amount'] for m in by_mode.values()), ZERO)
    exp_total = sum((e['amount'] for e in expenses), ZERO)
    day = DayBook.objects.filter(branch_id=bk.branch_id, date=d).order_by('status', 'cash_point_id').first() if bk.branch_id else None
    return dict(money=mrows, money_tot=mtot, by_mode=list(by_mode.values()), expenses=expenses, exp_total=exp_total,
                other_out=list(other_out.values()), other_total=sum((g['amount'] for g in other_out.values()), ZERO),
                sales=dict(gross=gross, discount=disc, returns=ret, net=sales, bills=len(bills)), collected=collected, day=day)


def expense_register(bk, d_from, d_to, head=None):
    money_ids = {a.pk for a in money_accounts(bk)}
    exp_ids = {a.pk for a in expense_accounts(bk)}
    rows = [(p, a) for p, a in bk.rows if d_from <= p.date <= d_to]
    docs = _docs(rows)
    out, by_head = [], defaultdict(lambda: ZERO)
    for (src, ref), lines in docs.items():
        if src in ('SALE', 'SALE_CANCEL', 'CARRY_REFUND', 'STOCK_RECON', 'DAY_DIFF', 'OPENING_STOCK'):
            continue
        paid_from = ', '.join(sorted({nice(a) for p, a in lines if a.pk in money_ids and p.amount < 0})) or 'Payable'
        for p, a in lines:
            if a.pk in exp_ids and p.amount != 0 and (not head or str(a.pk) == str(head)):
                out.append(dict(date=p.date, ref=ref, src=SRC_LABEL.get(src, src), head=a.name, detail=p.narration, paid_from=paid_from, amount=p.amount))
                by_head[a.name] += p.amount
    out.sort(key=lambda r: (r['date'], str(r['ref'])))
    heads = sorted(by_head.items(), key=lambda x: -x[1])
    return out, heads, sum(by_head.values(), ZERO)


def session_variance(org_id, branch_id, d_from, d_to):
    qs = CashSession.objects.filter(org_id=org_id, date__range=(d_from, d_to)).select_related('user', 'reviewed_by')
    days = DayBook.objects.filter(org_id=org_id, date__range=(d_from, d_to)).select_related('closed_by')
    if branch_id:
        qs, days = qs.filter(branch_id=branch_id), days.filter(branch_id=branch_id)
    sessions = list(qs.order_by('date', 'opened_on'))
    days = list(days.order_by('date'))
    tot = dict(short=sum((s.difference for s in sessions if s.difference < 0), ZERO), over=sum((s.difference for s in sessions if s.difference > 0), ZERO))
    dtot = dict(short=sum((x.difference for x in days if x.status == DayBook.CLOSED and x.difference < 0), ZERO),
                over=sum((x.difference for x in days if x.status == DayBook.CLOSED and x.difference > 0), ZERO))
    return sessions, days, tot, dtot


def profit_loss(bk, d_from, d_to):
    sections, s = R.income_statement(bk, d_from, d_to)
    sums = bk.sums(d_from, d_to)
    accts = bk.accounts()
    other_income, expenses = [], []
    for a in accts:
        if a.is_group:
            continue
        v = sums.get(a.pk, ZERO)
        if not v:
            continue
        if a.nature == GlAccount.INCOME and a.system_key not in ('sales', 'sales.return', 'sales.discount'):
            other_income.append(dict(acct=a, amount=-v))
        elif a.nature == GlAccount.EXPENSE and a.system_key != 'cogs':
            expenses.append(dict(acct=a, amount=v))
    k = lambda key: sums.get(bk.res.by_key[key].pk, ZERO) if key in bk.res.by_key else ZERO
    gross_sales = -k('sales')
    oi = sum((x['amount'] for x in other_income), ZERO)
    ex = sum((x['amount'] for x in expenses), ZERO)
    expenses.sort(key=lambda x: -x['amount'])
    return dict(gross_sales=gross_sales, returns=k('sales.return'), discount=k('sales.discount'), net_sales=s['net_sales'], cogs=s['cogs'],
                gross_profit=s['gross_profit'], other_income=other_income, other_income_total=oi, expenses=expenses, expense_total=ex,
                net_profit=s['gross_profit'] + oi - ex)


# ---------------------------------------------------------------------------------------------- COGS check (P&L)
def cogs_check(org_id, branch_id, d_from, d_to, limit=30):
    """Which items drive the cost of goods sold of the period. COGS = purchase_rate saved on the bill line x qty, so one
    item with a wrong purchase price (for example a box / carton price on a piece item) can push COGS above sales.
    Returns (rows, lines, totals): items whose cost is more than their sale value, biggest gap first, and the bill lines
    behind them."""
    from django.db.models import Sum, Min, Max, Count, F, Q, FloatField, ExpressionWrapper
    from item_pos.models import invoicedtl_list
    qs = invoicedtl_list.objects.filter(inv_id__org_id=org_id)
    if branch_id:
        qs = qs.filter(inv_id__branch_id=branch_id)
    if d_from:
        qs = qs.filter(inv_id__invoice_date__gte=d_from)
    if d_to:
        qs = qs.filter(inv_id__invoice_date__lte=d_to)
    sale = ExpressionWrapper(F('sales_rate') * F('qty'), output_field=FloatField())
    cost = ExpressionWrapper(F('purchase_rate') * F('qty'), output_field=FloatField())
    agg = (qs.values('item_id', 'item_id__item_no', 'item_id__item_name', 'item_id__purchase_price', 'item_id__sales_price')
           .annotate(tot_qty=Sum('qty'), sale=Sum(sale), cost=Sum(cost), n=Count('invdtl_id'),
                     pr_min=Min('purchase_rate'), pr_max=Max('purchase_rate'), sr_min=Min('sales_rate'), sr_max=Max('sales_rate')))
    tot_sale = tot_cost = 0.0
    rows = []
    for r in agg:
        s, c = float(r['sale'] or 0), float(r['cost'] or 0)
        tot_sale += s
        tot_cost += c
        if c > s:
            rows.append(dict(item_id=r['item_id'], item_no=r['item_id__item_no'], name=r['item_id__item_name'] or '',
                             qty=r['tot_qty'] or 0, n=r['n'], sale=s, cost=c, gap=c - s,
                             pr_min=r['pr_min'] or 0, pr_max=r['pr_max'] or 0, sr_min=r['sr_min'] or 0, sr_max=r['sr_max'] or 0,
                             item_pp=float(r['item_id__purchase_price'] or 0), item_sp=float(r['item_id__sales_price'] or 0)))
    rows.sort(key=lambda x: -x['gap'])
    gap_total = sum((x['gap'] for x in rows), 0.0)
    bad_items = [x['item_id'] for x in rows[:limit]]
    lines = []
    if bad_items:
        for r in (qs.filter(item_id__in=bad_items, purchase_rate__gt=F('sales_rate'))
                  .annotate(line_sale=sale, line_cost=cost)
                  .order_by('-line_cost')
                  .values('inv_id', 'inv_id__inv_no', 'inv_id__invoice_date', 'item_id__item_name', 'qty', 'sales_rate',
                          'purchase_rate', 'line_sale', 'line_cost', 'is_return', 'is_cancel_qty')[:limit * 2]):
            lines.append(r)
    totals = dict(sale=tot_sale, cost=tot_cost, gap=gap_total, n_items=len(rows),
                  cost_without_gap=tot_cost - gap_total)
    return rows[:limit], lines, totals
