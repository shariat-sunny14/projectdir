"""Others Expense Report (Others Expense List > Expense Report).

Expenses and carrying cost (rent_others_exps) of a date range, not canceled:
  * summary tiles: total, cash, mobile banking, bank
  * by expense type, by pay mode / account (bank / mobile banking account from Banks Setup)
  * every entry, with print and CSV.
Organization / branch default to the logged-in user's; a superuser picks any organization.
"""
from collections import OrderedDict
from datetime import date, datetime, timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from organizations.models import branchslist, organizationlst
from user_setup.models import access_list, lookup_values

from .exps_paymode import EXPS_PAY_MODES, mode_kind, mode_name, norm_mode
from .models import rent_others_exps

KIND_LABEL = {'cash': 'Cash', 'mb': 'Mobile Banking', 'bank': 'Bank'}


def _date(v, default):
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return default


def _int(v):
    return int(v) if str(v or '').isdigit() else None


def _account(e):
    """Account the expense was paid from (label), '' for cash / no account."""
    if e.bank_id_id and e.bank_id:
        b = e.bank_id
        return ('%s (%s)' % (b.bank_name or '', b.account_no)).strip() if b.account_no else (b.bank_name or '')
    if e.mb_account_id_id and e.mb_account_id:
        return e.mb_account_id.label
    return ''


REPORT_PAGE = '/others_expense_report/'


def report_allowed(user):
    """superuser, or the "Others Expense Report" page in User Setup > Access."""
    if user.is_superuser:
        return True
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=REPORT_PAGE, is_active=True).exists()


@login_required()
def othersExpenseReportAPI(request):
    user = request.user
    if not report_allowed(user):
        return redirect('/')
    g = request.GET
    today = date.today()

    # organization: the user's own; a superuser (no org) can pick one
    if user.is_superuser and not getattr(user, 'org_id', None):
        org_list = list(organizationlst.objects.filter(is_active=True).order_by('org_name'))
        org_id = _int(g.get('org_id')) or (org_list[0].org_id if org_list else None)
    else:
        org_list = list(organizationlst.objects.filter(is_active=True, org_id=getattr(user, 'org_id', None)))
        org_id = getattr(user, 'org_id', None)
    org = organizationlst.objects.filter(org_id=org_id).first() if org_id else None

    branches = list(branchslist.objects.filter(is_active=True, org_id=org_id).order_by('branch_name')) if org_id else []
    if 'branch_id' in g:
        branch_id = _int(g.get('branch_id'))            # '' = all branches
    else:
        branch_id = _int(getattr(user, 'branch_id', None))   # first open: the user's branch
    branch = next((b for b in branches if b.branch_id == branch_id), None)
    if branch is None:
        branch_id = None

    d_from = _date(g.get('from'), today.replace(day=1))
    d_to = _date(g.get('to'), today)
    if d_from > d_to:
        d_from, d_to = d_to, d_from

    kind_f = g.get('kind', 'all')            # all / expense / carrying
    type_f = _int(g.get('type'))
    mode_f = (g.get('mode') or '').strip()   # '' / cash / mb / bank / '1'..'9'

    qs = rent_others_exps.objects.none()
    if org_id:
        qs = rent_others_exps.objects.filter(org_id=org_id, is_canceled=False, other_exps_date__range=(d_from, d_to))
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        if kind_f == 'expense':
            qs = qs.filter(is_carrying_cost=False)
        elif kind_f == 'carrying':
            qs = qs.filter(is_carrying_cost=True)
        if type_f:
            qs = qs.filter(lookup_id=type_f)
        qs = qs.select_related('lookup_id', 'branch_id', 'bank_id', 'mb_account_id', 'inv_id', 'ss_creator').order_by('other_exps_date', 'other_exps_id')

    rows = []
    for e in qs:
        m = norm_mode(e.pay_mode)
        k = mode_kind(m)
        if mode_f in ('cash', 'mb', 'bank') and k != mode_f:
            continue
        if mode_f.isdigit() and m != mode_f:
            continue
        rows.append(dict(
            id=e.other_exps_id, date=e.other_exps_date,
            branch=e.branch_id.branch_name if e.branch_id_id and e.branch_id else '',
            type=(e.lookup_id.name if e.lookup_id_id and e.lookup_id else ('Carrying Cost' if e.is_carrying_cost else '-')),
            carrying=e.is_carrying_cost,
            reason=e.other_exps_reason or '',
            inv=(e.inv_id.inv_no or str(e.inv_id.inv_id)) if e.inv_id_id and e.inv_id else '',
            mode=m, mode_name=mode_name(m), kind=k,
            account=_account(e) or ('' if k == 'cash' else 'Others'),
            ref=' '.join(x for x in (e.pay_mob_number, e.pay_reference) if x),
            by=e.ss_creator.username if e.ss_creator_id and e.ss_creator else '',
            amount=round(float(e.other_exps_amt or 0), 2),
        ))

    total = round(sum(r['amount'] for r in rows), 2)
    tiles = OrderedDict((k, 0.0) for k in ('cash', 'mb', 'bank'))
    for r in rows:
        tiles[r['kind']] += r['amount']

    by_type = OrderedDict()
    for r in sorted(rows, key=lambda x: x['type'].lower()):
        t = by_type.setdefault(r['type'], dict(name=r['type'], n=0, cash=0.0, mb=0.0, bank=0.0, total=0.0))
        t['n'] += 1
        t[r['kind']] += r['amount']
        t['total'] += r['amount']
    by_type = sorted(by_type.values(), key=lambda x: -x['total'])
    for t in by_type:
        t['pct'] = round(t['total'] * 100 / total, 1) if total else 0
        t['entries'] = [r for r in rows if r['type'] == t['name']]          # date order
        t['exp'] = round(sum(r['amount'] for r in t['entries'] if not r['carrying']), 2)
        t['car'] = round(t['total'] - t['exp'], 2)
        t['avg'] = round(t['total'] / t['n'], 2) if t['n'] else 0
        t['last'] = t['entries'][-1]['date'] if t['entries'] else None

    by_acc = OrderedDict()
    for r in rows:
        key = (r['kind'], r['account'] or 'Cash')
        a = by_acc.setdefault(key, dict(kind=KIND_LABEL[r['kind']], account=r['account'] or 'Cash in hand', modes=set(), n=0, total=0.0))
        a['modes'].add(r['mode_name'])
        a['n'] += 1
        a['total'] += r['amount']
    order = {'cash': 0, 'mb': 1, 'bank': 2}
    by_acc = [dict(v, modes=', '.join(sorted(v['modes']))) for k, v in sorted(by_acc.items(), key=lambda kv: (order[kv[0][0]], kv[0][1] == 'Others', kv[0][1].lower()))]

    # day-wise
    by_day = OrderedDict()
    for r in rows:
        d = by_day.setdefault(r['date'], dict(date=r['date'], n=0, expense=0.0, carrying=0.0, total=0.0))
        d['n'] += 1
        d['carrying' if r['carrying'] else 'expense'] += r['amount']
        d['total'] += r['amount']
    by_day = list(by_day.values())
    day_max = max([d['total'] for d in by_day] or [0])
    for d in by_day:
        d['pct'] = round(d['total'] * 100 / day_max, 1) if day_max else 0

    days = (d_to - d_from).days + 1
    exp_total = round(sum(r['amount'] for r in rows if not r['carrying']), 2)
    car_total = round(total - exp_total, 2)
    period = ''
    if d_from == d_to == today:
        period = 'today'
    elif d_from == d_to == today - timedelta(days=1):
        period = 'yesterday'
    elif d_to == today and d_from == today - timedelta(days=6):
        period = '7'
    elif d_to == today and d_from == today.replace(day=1):
        period = 'month'
    elif d_to == today and d_from == today.replace(month=1, day=1):
        period = 'year'
    else:
        lm_end = today.replace(day=1) - timedelta(days=1)
        if d_from == lm_end.replace(day=1) and d_to == lm_end:
            period = 'lastmonth'

    context = {
        'org': org, 'org_list': org_list, 'org_id': org_id, 'is_super': user.is_superuser and not getattr(user, 'org_id', None),
        'branches': branches, 'branch': branch, 'branch_id': branch_id,
        'd_from': d_from, 'd_to': d_to, 'kind_f': kind_f, 'type_f': type_f, 'mode_f': mode_f,
        'types': lookup_values.objects.filter(identify_code='expense').order_by('name'),
        'pay_modes': EXPS_PAY_MODES,
        'rows': rows, 'total': total,
        'cash_total': round(tiles['cash'], 2), 'mb_total': round(tiles['mb'], 2), 'bank_total': round(tiles['bank'], 2),
        'by_type': by_type, 'by_acc': by_acc,
        'printed_on': datetime.now(),
        'by_day': by_day, 'days': days, 'avg_day': round(total / days, 2) if days else 0,
        'exp_total': exp_total, 'car_total': car_total,
        'exp_pct': round(exp_total * 100 / total, 1) if total else 0,
        'cash_pct': round(tiles['cash'] * 100 / total, 1) if total else 0,
        'mb_pct': round(tiles['mb'] * 100 / total, 1) if total else 0,
        'bank_pct': round(tiles['bank'] * 100 / total, 1) if total else 0,
        'top_type': by_type[0] if by_type else None,
        'period': period,
        'type_name': next((t.name for t in lookup_values.objects.filter(lookup_id=type_f)), '') if type_f else '',
    }
    return render(request, 'rent_others_exps/others_exps_report.html', context)
