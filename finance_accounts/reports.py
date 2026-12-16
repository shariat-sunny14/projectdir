"""Statements built from the projected postings: trial balance, profit & loss, balance sheet, ledgers, day book, party balances."""
from collections import defaultdict, OrderedDict
from datetime import timedelta
from decimal import Decimal

from .coa import Resolver
from .models import GlAccount
from .posting import postings, ZERO, SRC_LABEL, AFTER_CLOSE_TAG


class Book:
    """All postings of an org (optionally one branch) up to a date, resolved to accounts."""

    def __init__(self, org_id, branch_id=None, d_to=None, d_from=None):
        self.org_id, self.branch_id, self.d_to, self.d_from = int(org_id), branch_id, d_to, d_from
        self.res = Resolver(org_id)
        self.rows = []
        for p in postings(org_id, branch_id, d_from, d_to):
            a = self.res.get(p.key)
            self.rows.append((p, a))

    def accounts(self):
        return self.res.all()

    def sums(self, d_from=None, d_to=None):
        """{account id: Decimal net debit} for postings in the date range."""
        out = defaultdict(lambda: ZERO)
        for p, a in self.rows:
            if (d_from and p.date < d_from) or (d_to and p.date > d_to):
                continue
            out[a.pk] += p.amount
        return out


def _roll_up(accounts, sums):
    """Add leaf totals into their groups. Returns {id: total}."""
    by_id = {a.pk: a for a in accounts}
    total = defaultdict(lambda: ZERO)
    for aid, v in sums.items():
        a = by_id.get(aid)
        while a is not None:
            total[a.pk] += v
            a = by_id.get(a.parent_id)
    return total


def _depth(a, by_id):
    n = 0
    while a.parent_id and a.parent_id in by_id:
        n += 1
        a = by_id[a.parent_id]
    return n


def trial_balance(book, d_from, d_to):
    opening = book.sums(None, d_from - timedelta(days=1)) if d_from else {}
    period_dr, period_cr = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for p, a in book.rows:
        if (d_from and p.date < d_from) or (d_to and p.date > d_to):
            continue
        if p.amount > 0:
            period_dr[a.pk] += p.amount
        else:
            period_cr[a.pk] -= p.amount
    rows, tot = [], dict(od=ZERO, oc=ZERO, pd=ZERO, pc=ZERO, cd=ZERO, cc=ZERO)
    for a in book.accounts():
        if a.is_group:
            continue
        o = opening.get(a.pk, ZERO)
        pd, pc = period_dr.get(a.pk, ZERO), period_cr.get(a.pk, ZERO)
        cl = o + pd - pc
        if not (o or pd or pc):
            continue
        r = dict(acct=a, od=o if o > 0 else ZERO, oc=-o if o < 0 else ZERO, pd=pd, pc=pc, cd=cl if cl > 0 else ZERO, cc=-cl if cl < 0 else ZERO)
        for k in tot:
            tot[k] += r[k]
        rows.append(r)
    return rows, tot


def income_statement(book, d_from, d_to):
    sums = book.sums(d_from, d_to)
    accts = book.accounts()
    by_id = {a.pk: a for a in accts}
    roll = _roll_up(accts, sums)
    sections = []
    totals = {}
    for nature, sign in ((GlAccount.INCOME, -1), (GlAccount.EXPENSE, 1)):
        lines = []
        for a in accts:
            if a.nature != nature:
                continue
            v = roll.get(a.pk, ZERO) * sign
            if v == 0 and a.is_group:
                continue
            if v == 0 and not a.is_group:
                continue
            lines.append(dict(acct=a, amount=v, depth=_depth(a, by_id)))
        top = sum((roll.get(a.pk, ZERO) for a in accts if a.nature == nature and a.parent_id is None), ZERO) * sign
        totals[nature] = top
        sections.append(dict(title='Income' if nature == GlAccount.INCOME else 'Expenses', lines=lines, total=top))
    # handy subtotals
    def k(key):
        a = book.res.by_key.get(key)
        return sums.get(a.pk, ZERO) if a else ZERO
    net_sales = -(k('sales') + k('sales.return') + k('sales.discount'))
    cogs = k('cogs')
    summary = dict(net_sales=net_sales, cogs=cogs, gross_profit=net_sales - cogs,
                   income=totals.get(GlAccount.INCOME, ZERO), expense=totals.get(GlAccount.EXPENSE, ZERO),
                   net_profit=totals.get(GlAccount.INCOME, ZERO) - totals.get(GlAccount.EXPENSE, ZERO))
    return sections, summary


def balance_sheet(book, as_of):
    sums = book.sums(None, as_of)
    accts = book.accounts()
    by_id = {a.pk: a for a in accts}
    roll = _roll_up(accts, sums)
    profit = -sum((v for aid, v in sums.items() if by_id.get(aid) and by_id[aid].nature in (GlAccount.INCOME, GlAccount.EXPENSE)), ZERO)
    out = []
    totals = {}
    for nature, sign in ((GlAccount.ASSET, 1), (GlAccount.LIABILITY, -1), (GlAccount.EQUITY, -1)):
        lines = [dict(acct=a, amount=roll.get(a.pk, ZERO) * sign, depth=_depth(a, by_id)) for a in accts if a.nature == nature and roll.get(a.pk, ZERO)]
        t = sum((roll.get(a.pk, ZERO) for a in accts if a.nature == nature and a.parent_id is None), ZERO) * sign
        if nature == GlAccount.EQUITY:
            lines.append(dict(acct=None, name='Profit / loss to date (not yet closed)', amount=profit, depth=1))
            t += profit
        totals[nature] = t
        out.append(dict(title=dict(GlAccount.NATURES)[nature], lines=lines, total=t))
    return out, totals


def ledger(book, acct, d_from, d_to, party=None):
    """Lines of one account (and optionally one party) with running balance. acct may be a group (all leaves under it)."""
    ids = {acct.pk}
    if acct.is_group:
        stack = [acct.pk]
        kids = defaultdict(list)
        for a in book.accounts():
            if a.parent_id:
                kids[a.parent_id].append(a.pk)
        while stack:
            x = stack.pop()
            for k in kids.get(x, []):
                ids.add(k)
                stack.append(k)
    sign = 1 if acct.debit_normal else -1
    opening, lines = ZERO, []
    for p, a in book.rows:
        if a.pk not in ids:
            continue
        if party and (p.party_type, int(p.party_id or 0)) != party:
            continue
        if d_from and p.date < d_from:
            opening += p.amount
            continue
        if d_to and p.date > d_to:
            continue
        lines.append(p)
    lines.sort(key=lambda p: (p.date, str(p.ts or ''), p.src, p.ref))
    bal = opening
    out = []
    for p in lines:
        bal += p.amount
        out.append(dict(p=p, src=SRC_LABEL.get(p.src, p.src), dr=p.amount if p.amount > 0 else ZERO, cr=-p.amount if p.amount < 0 else ZERO, bal=bal * sign))
    return opening * sign, out, bal * sign, sign


def is_after_close(p):
    """Line of an entry an admin made after the branch's Day Close (afterclose.mark_postings)."""
    return (p.narration or '').startswith(AFTER_CLOSE_TAG)


def day_book(book, d_from, d_to, limit=3000, ac=''):
    """ac: '' every entry, 'only' only After Day Close entries, 'hide' without them."""
    docs = OrderedDict()
    rows = [(p, a) for p, a in book.rows if (not d_from or p.date >= d_from) and (not d_to or p.date <= d_to)]
    if ac == 'only':
        rows = [x for x in rows if is_after_close(x[0])]
    elif ac == 'hide':
        rows = [x for x in rows if not is_after_close(x[0])]
    rows.sort(key=lambda x: (x[0].date, x[0].src, str(x[0].ref)))
    for p, a in rows:
        key = (p.date, p.src, p.ref)
        d = docs.setdefault(key, dict(date=p.date, src=SRC_LABEL.get(p.src, p.src), ref=p.ref, narration=p.narration, lines=[],
                                      after_close=is_after_close(p), user_id=p.user_id))
        d['lines'].append(dict(acct=a, dr=p.amount if p.amount > 0 else ZERO, cr=-p.amount if p.amount < 0 else ZERO, party=p.party_type))
        if len(docs) > limit:
            break
    return list(docs.values())


def after_close_journal(book, d_from, d_to):
    """After Day Close Journal: the entries made after Day Close, per user (who saved them), with totals by account."""
    from django.contrib.auth import get_user_model
    from .cashdesk import uname
    rows = [(p, a) for p, a in book.rows if is_after_close(p) and (not d_from or p.date >= d_from) and (not d_to or p.date <= d_to)]
    by_user = OrderedDict()
    for p, a in sorted(rows, key=lambda x: (x[0].user_id or 0, x[0].date, str(x[0].ts or ''), x[0].src, str(x[0].ref))):
        u = by_user.setdefault(p.user_id or 0, dict(user_id=p.user_id, docs=OrderedDict(), totals=OrderedDict(), dr=ZERO, cr=ZERO))
        d = u['docs'].setdefault((p.date, p.src, p.ref), dict(date=p.date, ts=p.ts, src=SRC_LABEL.get(p.src, p.src), ref=p.ref,
                                                           narration=(p.narration or '')[len(AFTER_CLOSE_TAG):], lines=[]))
        dr, cr = (p.amount, ZERO) if p.amount > 0 else (ZERO, -p.amount)
        d['lines'].append(dict(acct=a, dr=dr, cr=cr))
        t = u['totals'].setdefault(a.pk, dict(acct=a, dr=ZERO, cr=ZERO))
        t['dr'] += dr
        t['cr'] += cr
        u['dr'] += dr
        u['cr'] += cr
    users = {x.pk: x for x in get_user_model().objects.filter(pk__in=[k for k in by_user if k])}
    out = []
    for k, u in by_user.items():
        u['name'] = uname(users.get(k)) if k in users else 'Unknown user'
        u['docs'] = list(u['docs'].values())
        u['totals'] = sorted(u['totals'].values(), key=lambda t: t['acct'].code)
        out.append(u)
    return out


def party_names(rows):
    """{(type, id): name} for the parties in the postings."""
    want = defaultdict(set)
    for p in rows:
        if p.party_id:
            want[p.party_type].add(int(p.party_id))
    names = {}
    if want.get('CLIENT'):
        from registrations.models import in_registrations
        for r in in_registrations.objects.filter(reg_id__in=want['CLIENT']).values('reg_id', 'full_name', 'mobile_number'):
            names[('CLIENT', r['reg_id'])] = ('%s %s' % (r['full_name'] or '', ('(%s)' % r['mobile_number']) if r['mobile_number'] else '')).strip()
    sup = want.get('SUPPLIER', set()) | want.get('B2B', set())
    if sup:
        from supplier_setup.models import suppliers
        for r in suppliers.objects.filter(supplier_id__in=sup).values('supplier_id', 'supplier_name'):
            names[('SUPPLIER', r['supplier_id'])] = names[('B2B', r['supplier_id'])] = r['supplier_name'] or ''
    if want.get('DRIVER'):
        from drivers_setup.models import drivers_list
        for r in drivers_list.objects.filter(driver_id__in=want['DRIVER']).values('driver_id', 'driver_name'):
            names[('DRIVER', r['driver_id'])] = r['driver_name'] or ''
    if want.get('STAFF'):
        from hrm.models import employeelst
        for r in employeelst.objects.filter(emp_id__in=want['STAFF']).values('emp_id', 'first_name', 'last_name'):
            names[('STAFF', r['emp_id'])] = ('%s %s' % (r['first_name'] or '', r['last_name'] or '')).strip()
    return names


def party_balances(book, key, as_of):
    """Balance per party on a control account (ar / ap / carrier / staff), debit positive."""
    acct = book.res.by_key.get(key)
    if acct is None:
        return [], ZERO
    bal = defaultdict(lambda: ZERO)
    plist = []
    for p, a in book.rows:
        if a.pk != acct.pk or (as_of and p.date > as_of):
            continue
        bal[(p.party_type, int(p.party_id or 0))] += p.amount
        plist.append(p)
    names = party_names(plist)
    rows = []
    for (pt, pid), v in bal.items():
        if v == 0:
            continue
        nm = 'Walk-in customers' if pt == 'WALKIN' else (names.get((pt, pid)) or ('%s #%s' % (pt.title(), pid) if pid else pt.title() or 'Not specified'))
        rows.append(dict(ptype=pt, pid=pid, name=nm, balance=v))
    rows.sort(key=lambda r: -abs(r['balance']))
    return rows, sum(bal.values(), ZERO)
