"""Pending alerts for the billing form, the bell panel and the side menu.

One place decides, for the logged-in user, which pending items are shown and how many:
  * the billing form button itself follows the user's Billing form button access (User Setup > Access)
  * a notification (bell list, counts, side menu count) needs that access AND the organization's flag in
    Organization Setup > Module Wise Notification Access Info (is_delivery_chalan, is_grn, ... ,
    is_cash_review, is_noncash_verify); items whose billing badge is staff-only stay staff-only here too
  * Cash Closing Review  = closed cash sessions not yet accepted (same number as the "N waiting" tag)
  * bKash / Card Verification = non-cash payments of the last 30 days still waiting (same as its tag)
The two cash numbers are read from the database and kept for a short time (CACHE_SECONDS) so a page
load does not recount them every time; the Accept / Verify buttons clear them at once.
"""
import json
import os
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache

CACHE_SECONDS = 60

# billing form button access codes (feature_list.feature_page_link)
CASH_REVIEW_CODE = 'CASHREVIEWBTNACCSS'
NONCASH_CODE = 'NONCASHVERBTNACCSS'

CASH_REVIEW_URL = '/accounts/cash-review/'
NONCASH_URL = '/accounts/noncash-verify/'

# item key -> organizationlst flag (Organization Setup > Module Wise Notification Access Info)
ORG_FLAG = {
    'cash_review': 'is_cash_review', 'noncash': 'is_noncash_verify', 'manual_chalan': 'is_manual_chalan',
    'del_chalan': 'is_delivery_chalan', 'stock_recon': 'is_stock_recon', 'store_trans': 'is_store_trans',
    'mretrec': 'is_mrr', 'lp': 'is_lp', 'grn': 'is_grn',
    'due_chalan': 'is_delivery_chalan',   # Due Bill Chalan Approval follows the Delivery Chalan notification flag
}

# key, label, access code, link the badge / menu item opens, staff only (as on the billing form)
ITEMS = [
    ('cash_review', 'Cash Closing Review', CASH_REVIEW_CODE, CASH_REVIEW_URL, False),
    ('noncash', 'bKash / Card Verification', NONCASH_CODE, NONCASH_URL, False),
    ('manual_chalan', 'UnApprove Chalan List', 'UNAPPROCHALANBACC', '/pending_approval_manual_chalan/', False),
    ('del_chalan', 'Delivery Chalan', 'DELCHALANBTNACCSS', '/delivery_chalan_services/', False),
    ('due_chalan', 'Due Bill Chalan Approval', 'DUECHALANAPPBTNACCSS', '/due_bill_chalan_approval/', False),
    ('stock_recon', 'Stock Reconciliation', 'STOCKRECBTNACCESS', '/stock_reconciliation_service/', True),
    ('store_trans', 'Store Transfer', 'STORETRANSBTNACCESS', '/stock_store_transfer_list_services/', True),
    ('mretrec', 'Manual Return Receive', 'MANUITMRRBTNACCSS', '/manual_return_receive_service/', True),
    ('lp', 'Local Purchase Approval', 'LPRECBTNACCSS', '/local_purchase_approval_list/', True),
    ('grn', 'GRN (Without GRN) Approval', 'GRNRBTNACCSS', '/stock_receive_without_grn_list/', True),
]


def _int(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _access_codes(user):
    from user_setup.models import access_list
    return set(access_list.objects.filter(user_id=user, is_active=True)
               .values_list('feature_id__feature_page_link', flat=True))


def _org_flags(org_id):
    """{item key: True/False} from the organization's notification flags (all off when not found / not migrated)."""
    try:
        from organizations.models import organizationlst
        row = organizationlst.objects.filter(org_id=org_id).values(*set(ORG_FLAG.values())).first() or {}
    except Exception:
        row = {}
    return {k: bool(row.get(f)) for k, f in ORG_FLAG.items()}


def _notification_json():
    path = os.path.join(settings.BASE_DIR, 'notification_data', 'notification_data.json')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _json_counts(user, data, all_branches=False):
    org = str(user.org_id)
    key = '%s_%s' % (user.org_id, user.branch_id)

    def org_n(group, field='unapproved_count'):
        return _int(((data.get(group) or {}).get(org) or {}).get(field))

    return {
        'manual_chalan': org_n('grouped_manual_chalan', 'pending_count'),
        'del_chalan': (sum(_int(v.get('pen_del_chalan_count')) for k, v in (data.get('grouped_invoice') or {}).items()
                           if k.startswith(org + '_') and isinstance(v, dict)) if all_branches else
                       _int(((data.get('grouped_invoice') or {}).get(key) or {}).get('pen_del_chalan_count'))),
        'stock_recon': org_n('grouped_stock_recon'),
        'store_trans': org_n('grouped_trans'),
        'mretrec': org_n('grouped_mretrec'),
        'lp': org_n('grouped_lp'),
        'grn': org_n('grouped_grn'),
    }


def _cache_key(kind, org_id, branch_id):
    return 'fa_alerts:%s:%s:%s' % (kind, org_id or 0, branch_id or 0)


def bust(org_id, branch_id=None):
    """Forget the kept cash numbers (call after Accept / Verify so the badges change at once)."""
    try:
        keys = []
        for kind in ('review', 'noncash'):
            keys += [_cache_key(kind, org_id, branch_id), _cache_key(kind, org_id, None)]
        cache.delete_many(keys)
    except Exception:
        pass


def _cached(kind, org_id, branch_id, make):
    key = _cache_key(kind, org_id, branch_id)
    try:
        hit = cache.get(key)
        if hit is not None:
            return hit
    except Exception:
        hit = None
    val = make()
    try:
        cache.set(key, val, CACHE_SECONDS)
    except Exception:
        pass
    return val


def cash_review_info(org_id, branch_id):
    """Closed days (Day Close) and closed cash sessions waiting for the manager (branch, or the whole organization)."""
    def make():
        from .cashdesk import uname
        from .models import CashSession, DayBook
        q = CashSession.objects.filter(status=CashSession.CLOSED)
        q = q.filter(branch_id=branch_id) if branch_id else q.filter(org_id=org_id)
        dq = DayBook.objects.filter(status=DayBook.CLOSED, reviewed_on__isnull=True)
        dq = dq.filter(branch_id=branch_id) if branch_id else dq.filter(org_id=org_id)
        rows = []
        picked = list(q.select_related('user').order_by('-closed_on', '-opened_on')[:50])
        dpicked = list(dq.select_related('closed_by').order_by('-date')[:50])
        try:
            from organizations.models import branchslist
            bname = dict(branchslist.objects.filter(branch_id__in={s.branch_id for s in picked + dpicked}).values_list('branch_id', 'branch_name'))
        except Exception:
            bname = {}
        for d in dpicked:
            rows.append(dict(no='Day Close %s' % d.date.strftime('%d %b'), date=d.date.isoformat(), cashier=uname(d.closed_by),
                             counter='Whole branch', branch_id=d.branch_id, branch=bname.get(d.branch_id, ''),
                             closed=d.closed_on.strftime('%d %b %Y %I:%M %p') if d.closed_on else ''))
        for s in picked:
            rows.append(dict(no=s.no, date=s.date.isoformat() if s.date else '', cashier=uname(s.user),
                             counter=s.counter or '', branch_id=s.branch_id, branch=bname.get(s.branch_id, ''),
                             closed=s.closed_on.strftime('%d %b %Y %I:%M %p') if s.closed_on else ''))
        return dict(count=q.count() + dq.count(), rows=rows)
    return _cached('review', org_id, branch_id, make)


def noncash_info(org_id, branch_id):
    """bKash / card / cheque payments of the last 30 days still waiting to be checked, by pay mode."""
    def make():
        from . import cashdesk as CD
        today = CD.today()
        rows = CD.noncash_rows(org_id, branch_id, today - timedelta(days=30), today, 'PENDING')
        by = {}
        for r in rows:
            m = by.setdefault(r['mode'], dict(mode=r['mode'], n=0, amount=0.0, oldest=r['date']))
            m['n'] += 1
            m['amount'] += float(r['amount'] or 0)
            if r['date'] < m['oldest']:
                m['oldest'] = r['date']
        modes = sorted(by.values(), key=lambda m: -m['n'])
        for m in modes:
            m['amount'] = '{:,.2f}'.format(m['amount'])
            m['oldest'] = m['oldest'].strftime('%d %b %Y') if hasattr(m['oldest'], 'strftime') else str(m['oldest'])
        return dict(count=len(rows), modes=modes)
    return _cached('noncash', org_id, branch_id, make)


def build(user):
    codes = _access_codes(user)
    staff = bool(getattr(user, 'is_admin', False))   # admin-only notifications (was is_staff)
    # is_staff users see every branch of their organization (cash review, bKash/card, delivery chalan)
    all_branches = bool(user.is_staff)
    data = _notification_json()
    counts = _json_counts(user, data, all_branches)
    org_id = _int(user.org_id)
    branch_id = None if all_branches else (_int(user.branch_id) or None)
    del_rows = []
    if all_branches:
        for k, v in sorted((data.get('grouped_invoice') or {}).items()):
            if k.startswith('%s_' % org_id) and isinstance(v, dict):
                del_rows += v.get('details') or []

    flags = _org_flags(org_id) if org_id else {}
    btn, show = {'billing': 'BILLINGFORMACCESSBTN' in codes}, {}   # billing: "Billing Form Button Access" (Invoice List / Accounts pages)
    for key, _label, code, _url, staff_only in ITEMS:
        btn[key] = code in codes                                  # billing form button
        show[key] = btn[key] and (staff or not staff_only) and flags.get(key, False)   # notification

    review = noncash = None
    if show['cash_review'] and org_id:
        try:
            review = cash_review_info(org_id, branch_id)
        except Exception:
            review = None
    if show['noncash'] and org_id:
        try:
            noncash = noncash_info(org_id, branch_id)
        except Exception:
            noncash = None
    due = None
    if show.get('due_chalan') and org_id:
        try:
            from deliver_chalan.due_guard import pending_request_info
            due = pending_request_info(org_id, branch_id)
        except Exception:
            due = None
    counts['due_chalan'] = due['count'] if due else 0
    counts['cash_review'] = review['count'] if review else 0
    counts['noncash'] = noncash['count'] if noncash else 0

    urls = {key: url for key, _l, _c, url, _s in ITEMS}
    if all_branches:
        urls['cash_review'] += '?org=%s&branch=' % org_id    # All branches
        urls['noncash'] += '?org=%s&branch=' % org_id        # All branches
    else:
        qs = '?org=%s' % org_id + ('&branch=%s' % branch_id if branch_id else '')
        urls['cash_review'] += qs
        urls['noncash'] += qs

    nav, total, items = {}, 0, []
    for key, label, _code, url, _s in ITEMS:
        n = counts.get(key, 0) if show[key] else 0
        if show[key]:
            items.append(dict(key=key, label=label, count=n, url=urls[key]))
        if n:
            nav[url] = nav.get(url, 0) + n
            total += n
    return dict(btn=btn, show=show, count={k: (counts.get(k, 0) if show[k] else 0) for k in show}, nav=nav,
                total=total, items=items, urls=urls, review=review, noncash=noncash,
                all_branches=all_branches, del_rows=del_rows, due_rows=(due or {}).get('rows') or [])


def pending_alerts(request):
    """Context processor: {{ pa }} on every page."""
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    try:
        return {'pa': build(user)}
    except Exception:
        return {'pa': {}}
