"""Delivery Chalan Report (side menu: Delivery Chalan > Delivery Chalan Report).

Which store delivered which item, how much, on which chalan: billing chalans and manual chalans.
Filters: period, branch, store, item, supplier, chalan type (billing / manual), manual status, search.
Views: Store-wise (store > items), Item-wise (item > stores), Supplier-wise, Chalan-wise and every line.
Print looks like the Accounts reports (letterhead, title pill, footer on every page, sign block).

Access: the "/delivery_chalan_report/" page in User Setup > Access (superusers always).
Organization is the user's own (a superuser picks one); branch is the user's own unless staff / superuser.
"""
import csv
from collections import OrderedDict
from datetime import date, datetime, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from item_setup.models import item_supplierdtl, items
from organizations.models import branchslist, organizationlst
from store_setup.models import store
from supplier_setup.models import suppliers
from user_setup.models import access_list

from .models import delivery_Chalandtl_list, manual_delivery_info

REPORT_PAGE = '/delivery_chalan_report/'
DETAIL_LIMIT = 3000   # lines drawn on screen; totals always cover every line, CSV has every line


def _allowed(user):
    if user.is_superuser:
        return True
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=REPORT_PAGE, is_active=True).exists()


def _int(v):
    v = str(v or '').strip()
    return int(v) if v.isdigit() else None


def _date(v, default):
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return default


def _uname(u):
    if not u:
        return ''
    n = ' '.join(x for x in (getattr(u, 'first_name', None), getattr(u, 'last_name', None)) if x and x != 'None')
    return n or getattr(u, 'username', '') or ''


def _org_head(org_id):
    try:
        from finance_accounts.views import _org_head as head
        return head(org_id)
    except Exception:
        o = organizationlst.objects.filter(org_id=org_id).first()
        name = (o.org_name if o else '') or ''
        return dict(name=name, address=getattr(o, 'address', '') or '', phone='', email='', logo='',
                    initials=''.join(w[0] for w in (name or 'A').split()[:2]).upper())


def _period_key(d_from, d_to, today):
    if d_from == d_to == today:
        return 'today'
    if d_from == d_to == today - timedelta(days=1):
        return 'yesterday'
    if d_to == today and d_from == today - timedelta(days=6):
        return '7'
    if d_to == today and d_from == today.replace(day=1):
        return 'month'
    last_end = today.replace(day=1) - timedelta(days=1)
    if d_from == last_end.replace(day=1) and d_to == last_end:
        return 'lastmonth'
    if d_to == today and d_from == today.replace(month=1, day=1):
        return 'year'
    return ''


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _q(v):
    """qty for show: 12 / 12.5 / 12.25"""
    v = round(v, 2)
    return int(v) if v == int(v) else v


@login_required()
def deliveryChalanReportAPI(request):
    user = request.user
    if not _allowed(user):
        return redirect('/')
    g = request.GET
    today = date.today()

    # ---- organization / branch
    if user.is_superuser:
        org_list = list(organizationlst.objects.filter(is_active=True).order_by('org_name'))
        org_id = _int(g.get('org')) or _int(getattr(user, 'org_id', None)) or (org_list[0].org_id if org_list else None)
    else:
        org_id = _int(getattr(user, 'org_id', None))
        org_list = list(organizationlst.objects.filter(org_id=org_id))
    user_branch = _int(getattr(user, 'branch_id', None))
    can_pick_branch = bool(user.is_superuser or user.is_staff or not user_branch)
    branches = list(branchslist.objects.filter(is_active=True, org_id=org_id).order_by('branch_name')) if org_id else []
    if not can_pick_branch:
        branch_id = user_branch
    elif 'branch' in g:
        branch_id = _int(g.get('branch'))          # '' = all branches
    else:
        branch_id = None if (user.is_superuser or user.is_staff) else user_branch
    branch = next((b for b in branches if b.branch_id == branch_id), None)
    if branch is None and can_pick_branch:
        branch_id = None

    # ---- period + filters
    d_from = _date(g.get('from'), today.replace(day=1))
    d_to = _date(g.get('to'), today)
    if d_from > d_to:
        d_from, d_to = d_to, d_from
    store_f = _int(g.get('store'))
    item_f = _int(g.get('item'))
    supp_f = _int(g.get('supplier'))
    ctype = g.get('ctype') or 'all'            # all / billing / manual
    status_f = g.get('status') or 'all'        # all / approved / pending  (manual chalan approval)
    search = (g.get('q') or '').strip()
    view = g.get('view') or 'store'            # store / item / supplier / chalan / lines

    # ---- dropdown lists
    store_qs = store.objects.filter(org_id=org_id, is_active=True) if org_id else store.objects.none()
    if branch_id:
        store_qs = store_qs.filter(Q(branch_id=branch_id) | Q(branch_id__isnull=True))
    store_list = list(store_qs.order_by('store_name').values('store_id', 'store_name'))
    used = delivery_Chalandtl_list.objects.filter(chalan_id__org_id=org_id) if org_id else delivery_Chalandtl_list.objects.none()
    item_list = list(items.objects.filter(item_id__in=used.values('item_id')).order_by('item_name')
                     .values('item_id', 'item_no', 'item_name'))
    supp_list = list(suppliers.objects.filter(Q(org_id=org_id) | Q(supplier_id2items__item_id2chalandtl__chalan_id__org_id=org_id))
                     .distinct().order_by('supplier_name').values('supplier_id', 'supplier_name')) if org_id else []

    # ---- the lines
    qs = delivery_Chalandtl_list.objects.none()
    if org_id:
        qs = delivery_Chalandtl_list.objects.filter(chalan_id__org_id=org_id, chalan_id__create_date__range=(d_from, d_to))
        if branch_id:
            qs = qs.filter(chalan_id__branch_id=branch_id)
        if store_f:
            qs = qs.filter(deliver_store_id=store_f)
        if item_f:
            qs = qs.filter(item_id=item_f)
        if supp_f:
            qs = qs.filter(Q(item_id__supplier_id=supp_f) |
                           Q(item_id__in=item_supplierdtl.objects.filter(supplier_id=supp_f).values('item_id')))
        if ctype == 'billing':
            qs = qs.filter(chalan_id__is_manual_chalan=False)
        elif ctype == 'manual':
            qs = qs.filter(chalan_id__is_manual_chalan=True)
        if status_f == 'approved':
            qs = qs.filter(Q(chalan_id__is_manual_chalan=False) | Q(chalan_id__is_approved=True))
        elif status_f == 'pending':
            qs = qs.filter(chalan_id__is_manual_chalan=True, chalan_id__is_approved=False)
        if search:
            sq = (Q(chalan_id__inv_id__inv_no__icontains=search) | Q(chalan_id__inv_id__customer_name__icontains=search)
                  | Q(chalan_id__inv_id__mobile_number__icontains=search) | Q(item_id__item_name__icontains=search)
                  | Q(item_id__item_no__icontains=search)
                  | Q(chalan_id__chalan_id2mdeli_info__customer_name__icontains=search)
                  | Q(chalan_id__chalan_id2mdeli_info__mobile_number__icontains=search)
                  | Q(chalan_id__chalan_id2mdeli_info__order_no__icontains=search))
            if search.isdigit() and qs.filter(chalan_id=int(search)).exists():
                qs = qs.filter(chalan_id=int(search))      # a chalan no: only that chalan
            else:
                qs = qs.filter(sq).distinct()

    raw = list(qs.order_by('chalan_id__create_date', 'chalan_id', 'chanaldtl_id').values(
        'chanaldtl_id', 'chalan_id', 'chalan_id__create_date', 'chalan_id__is_manual_chalan', 'chalan_id__is_approved',
        'chalan_id__branch_id__branch_name', 'chalan_id__inv_id', 'chalan_id__inv_id__inv_no',
        'chalan_id__inv_id__customer_name', 'chalan_id__inv_id__mobile_number',
        'chalan_id__ss_creator__username', 'chalan_id__ss_creator__first_name', 'chalan_id__ss_creator__last_name',
        'item_id', 'item_id__item_no', 'item_id__item_name', 'item_id__supplier_id', 'item_id__supplier_id__supplier_name',
        'deliver_store', 'deliver_store__store_name', 'deliver_qty', 'is_cancel_qty', 'is_extra_item'))

    # manual chalans: customer from manual_delivery_info
    manual_ids = {r['chalan_id'] for r in raw if r['chalan_id__is_manual_chalan']}
    minfo = {}
    if manual_ids:
        for m in manual_delivery_info.objects.filter(chalan_id__in=manual_ids).values(
                'chalan_id', 'customer_name', 'mobile_number', 'order_no'):
            minfo.setdefault(m['chalan_id'], m)

    # item without a main supplier: its first supplier from Item Setup > suppliers
    no_supp = {r['item_id'] for r in raw if not r['item_id__supplier_id']}
    alt_supp = {}
    if no_supp:
        for d in (item_supplierdtl.objects.filter(item_id__in=no_supp, supplier_id__isnull=False)
                  .order_by('pk').values('item_id', 'supplier_id', 'supplier_id__supplier_name')):
            alt_supp.setdefault(d['item_id'], (d['supplier_id'], d['supplier_id__supplier_name'] or ''))

    rows = []
    for r in raw:
        manual = bool(r['chalan_id__is_manual_chalan'])
        mi = minfo.get(r['chalan_id'], {}) if manual else {}
        dq, cq = _num(r['deliver_qty']), _num(r['is_cancel_qty'])
        by = ' '.join(x for x in (r['chalan_id__ss_creator__first_name'], r['chalan_id__ss_creator__last_name']) if x and x != 'None')
        rows.append(dict(
            id=r['chanaldtl_id'], chalan=r['chalan_id'], date=r['chalan_id__create_date'],
            manual=manual, approved=bool(r['chalan_id__is_approved']) if manual else True,
            branch=r['chalan_id__branch_id__branch_name'] or '',
            inv_no=(r['chalan_id__inv_id__inv_no'] or r['chalan_id__inv_id'] or '') if not manual else (mi.get('order_no') or ''),
            customer=(mi.get('customer_name') if manual else r['chalan_id__inv_id__customer_name']) or '',
            mobile=(mi.get('mobile_number') if manual else r['chalan_id__inv_id__mobile_number']) or '',
            by=by or r['chalan_id__ss_creator__username'] or '',
            item_id=r['item_id'], item_no=r['item_id__item_no'] or '', item=r['item_id__item_name'] or '',
            supp_id=r['item_id__supplier_id'] or alt_supp.get(r['item_id'], (None, ''))[0],
            supplier=r['item_id__supplier_id__supplier_name'] or alt_supp.get(r['item_id'], (None, ''))[1] or '',
            store_id=r['deliver_store'], store=r['deliver_store__store_name'] or 'No store',
            dq=dq, cq=cq, net=dq - cq, extra=bool(r['is_extra_item']),
        ))

    # ---- totals
    tot = dict(dq=sum(x['dq'] for x in rows), cq=sum(x['cq'] for x in rows))
    tot['net'] = tot['dq'] - tot['cq']
    chalans = {x['chalan'] for x in rows}
    manual_ch = {x['chalan'] for x in rows if x['manual']}
    pending_ch = {x['chalan'] for x in rows if x['manual'] and not x['approved']}
    kpi = dict(chalans=len(chalans), billing=len(chalans - manual_ch), manual=len(manual_ch), pending=len(pending_ch),
               items=len({x['item_id'] for x in rows}), stores=len({x['store_id'] for x in rows}), lines=len(rows),
               dq=_q(tot['dq']), cq=_q(tot['cq']), net=_q(tot['net']))

    def group(key, label, sub_key, sub_label, extra=None):
        """rows grouped by key, each with its sub rows (sub_key) and totals; biggest net first."""
        out = OrderedDict()
        for x in rows:
            gk = x[key]
            g_ = out.get(gk)
            if g_ is None:
                g_ = out[gk] = dict(key=gk, name=x[label], dq=0.0, cq=0.0, net=0.0, ch=set(), subs=OrderedDict())
                if extra:
                    g_.update({k: x[k] for k in extra})
            g_['dq'] += x['dq']; g_['cq'] += x['cq']; g_['net'] += x['net']; g_['ch'].add(x['chalan'])
            s = g_['subs'].get(x[sub_key])
            if s is None:
                s = g_['subs'][x[sub_key]] = dict(name=x[sub_label], no=x.get('item_no', '') if sub_key == 'item_id' else '',
                                                   supplier=x['supplier'] if sub_key == 'item_id' else '',
                                                   dq=0.0, cq=0.0, net=0.0, ch=set(), last=None)
            s['dq'] += x['dq']; s['cq'] += x['cq']; s['net'] += x['net']; s['ch'].add(x['chalan'])
            s['last'] = max(s['last'], x['date']) if s['last'] else x['date']
        res = []
        top = max([abs(v['net']) for v in out.values()] or [0]) or 1
        for g_ in sorted(out.values(), key=lambda v: -v['net']):
            subs = sorted(g_['subs'].values(), key=lambda v: -v['net'])
            for s in subs:
                s['chalans'] = len(s.pop('ch'))
                s['dq'], s['cq'], s['net'] = _q(s['dq']), _q(s['cq']), _q(s['net'])
            g_['subs'] = subs
            g_['chalans'] = len(g_.pop('ch'))
            g_['pct'] = round(abs(g_['net']) * 100 / top, 1)
            g_['share'] = round(g_['net'] * 100 / tot['net'], 1) if tot['net'] else 0
            g_['dq'], g_['cq'], g_['net'] = _q(g_['dq']), _q(g_['cq']), _q(g_['net'])
            res.append(g_)
        return res

    by_store = group('store_id', 'store', 'item_id', 'item')
    by_item = group('item_id', 'item', 'store_id', 'store', extra=('item_no', 'supplier'))
    for x in rows:
        if not x['supp_id']:
            x['supp_id'], x['supplier_k'] = 0, 'No supplier'
        else:
            x['supplier_k'] = x['supplier'] or 'No supplier'
    by_supp = group('supp_id', 'supplier_k', 'item_id', 'item')

    # chalan-wise: one block per chalan
    ch_map = OrderedDict()
    for x in rows:
        c = ch_map.get(x['chalan'])
        if c is None:
            c = ch_map[x['chalan']] = dict(chalan=x['chalan'], date=x['date'], manual=x['manual'], approved=x['approved'],
                                           branch=x['branch'], inv_no=x['inv_no'], customer=x['customer'], mobile=x['mobile'],
                                           by=x['by'], lines=[], dq=0.0, cq=0.0, net=0.0, stores=set())
        c['lines'].append(x)
        c['dq'] += x['dq']; c['cq'] += x['cq']; c['net'] += x['net']; c['stores'].add(x['store'])
    by_chalan = list(ch_map.values())
    for c in by_chalan:
        c['stores'] = ', '.join(sorted(c['stores']))
        c['dq'], c['cq'], c['net'] = _q(c['dq']), _q(c['cq']), _q(c['net'])
    for x in rows:
        x['dq'], x['cq'], x['net'] = _q(x['dq']), _q(x['cq']), _q(x['net'])

    names = dict(
        store=next((s['store_name'] for s in store_list if s['store_id'] == store_f), ''),
        item=next((i['item_name'] for i in item_list if i['item_id'] == item_f), ''),
        supplier=next((s['supplier_name'] for s in supp_list if s['supplier_id'] == supp_f), ''),
    )
    view_titles = OrderedDict([('store', 'Store-wise'), ('item', 'Item-wise'), ('supplier', 'Supplier-wise'),
                               ('chalan', 'Chalan-wise'), ('lines', 'All Lines')])
    if view not in view_titles:
        view = 'store'

    # ---- CSV: every line
    if g.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="delivery_chalan_report_%s_%s.csv"' % (d_from, d_to)
        resp.write('﻿')
        w = csv.writer(resp)
        w.writerow(['SL', 'Date', 'Chalan No', 'Type', 'Status', 'Branch', 'Invoice / Order No', 'Customer', 'Mobile',
                    'Store', 'Item Code', 'Item', 'Supplier', 'Delivered Qty', 'Cancel Qty', 'Net Qty', 'Created By'])
        for i, x in enumerate(rows, 1):
            w.writerow([i, x['date'].strftime('%d-%m-%Y') if x['date'] else '', x['chalan'],
                        'Manual' if x['manual'] else 'Billing', 'Approved' if x['approved'] else 'Pending', x['branch'],
                        x['inv_no'], x['customer'], x['mobile'], x['store'], x['item_no'], x['item'], x['supplier'],
                        x['dq'], x['cq'], x['net'], x['by']])
        return resp

    context = dict(
        org_list=org_list, org_id=org_id, is_super=user.is_superuser, branches=branches, branch_id=branch_id,
        branch=branch, can_pick_branch=can_pick_branch,
        d_from=d_from, d_to=d_to, period=_period_key(d_from, d_to, today),
        store_list=store_list, item_list=item_list, supp_list=supp_list,
        store_f=store_f, item_f=item_f, supp_f=supp_f, ctype=ctype, status_f=status_f, search=search, names=names,
        view=view, view_title=view_titles[view], view_titles=view_titles,
        kpi=kpi, by_store=by_store, by_item=by_item, by_supp=by_supp, by_chalan=by_chalan,
        rows=rows[:DETAIL_LIMIT], rows_cut=len(rows) > DETAIL_LIMIT, rows_total=len(rows), detail_limit=DETAIL_LIMIT,
        org=_org_head(org_id) if org_id else {}, printed_by=_uname(user), printed_on=timezone.localtime(),
        filtered=bool(store_f or item_f or supp_f or ctype != 'all' or status_f != 'all' or search),
    )
    return render(request, 'deliver_chalan/delivery_chalan_report.html', context)
