"""After Day Close in the reports.

The report views are not changed. Each report's JSON view is wrapped (split_report, used in the apps' urls.py) and run:

1. once in 'exclude' mode: every row an admin created after Day Close (see afterclose.AfterCloseEntry) is left out, so the
   normal figures (Cash / Bank / Mobile Bank Collection Descriptions, cash on hand, remaining collection ...) are exactly
   what they were at Day Close;
2. once more per user who worked after Day Close in the report's dates, in 'only' mode: only that user's after-close rows.
   That result is added to the JSON as after_close_users = [{user_id, user_name, data}], and the page shows it in its own
   'After Day Close' section (templates/after_close/ac_report_panel.html).

The modes work on the default manager of the money tables below (Model.objects ...), only while a wrapped report runs.
"""
import json
import threading
from datetime import datetime, timedelta
from functools import wraps

from django.http import JsonResponse
from django.utils import timezone

_local = threading.local()

# money / stock tables the reports read; rows created after Day Close are split out of them
REPORT_MODELS = ('item_pos.payment_list', 'item_pos.invoicedtl_list', 'item_pos.rent_others_exps', 'item_pos.carrying_cost_payments',
                 'item_pos.without_invoice_collection', 'clients_transection.paymentsdtls', 'bank_statement.daily_bank_statement',
                 'hrm.employeesalary', 'loan_management.LoanTransaction', 'local_purchase.local_purchase',
                 'local_purchase_return.lp_return_details', 'manual_return_receive.manual_return_receive',
                 'credit_management.credit_transactions')
_installed = []


def _mode():
    return getattr(_local, 'mode', None)


def _ids(label):
    m = _mode()
    cache = m.setdefault('cache', {})
    if label not in cache:
        from .models import AfterCloseEntry
        qs = AfterCloseEntry.objects.filter(model_label=label, action=AfterCloseEntry.CREATE)
        if m.get('branch_id'):
            qs = qs.filter(branch_id=m['branch_id'])
        if m['mode'] == 'only' and m.get('user_id'):
            qs = qs.filter(user_id=m['user_id'])
        cache[label] = [int(p) for p in qs.values_list('object_pk', flat=True) if str(p).isdigit()]
    return cache[label]


def _wrap(manager, label):
    orig = manager.get_queryset

    def get_queryset():
        qs = orig()
        m = _mode()
        if not m:
            return qs
        try:
            ids = _ids(label)
        except Exception as e:
            print('After Day Close report filter error:', e)
            return qs
        if m['mode'] == 'only':
            return qs.filter(pk__in=ids) if ids else qs.none()
        return qs.exclude(pk__in=ids) if ids else qs
    manager.get_queryset = get_queryset


def install():
    if _installed:
        return
    from django.apps import apps
    for name in REPORT_MODELS:
        try:
            model = apps.get_model(name)
        except (LookupError, ValueError):
            continue
        label = model._meta.label_lower
        seen = set()
        for mgr in [model._default_manager] + [getattr(model, 'objects', None)]:
            if mgr is None or id(mgr) in seen:
                continue
            seen.add(id(mgr))
            _wrap(mgr, label)
        _installed.append(label)


class report_mode:
    def __init__(self, mode, branch_id=None, user_id=None):
        self.m = {'mode': mode, 'branch_id': branch_id, 'user_id': user_id}

    def __enter__(self):
        self.prev = _mode()
        _local.mode = self.m

    def __exit__(self, *a):
        _local.mode = self.prev


def _date(v):
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def _params(request):
    d = request.POST if request.method == 'POST' else request.GET
    branch = d.get('branch_id') or d.get('branch')
    branch = int(branch) if branch and str(branch).isdigit() else None
    return d, branch


def range_dates(request):
    d, _ = _params(request)
    d1 = _date(d.get('start_from') or d.get('due_from') or d.get('from_date'))
    d2 = _date(d.get('end_from') or d.get('due_to') or d.get('to_date')) or d1
    if not d1:
        d1 = d2 = timezone.localdate()
    return (d2, d1) if d1 > d2 else (d1, d2)


def last_8_days(request):
    t = timezone.localdate()
    return t - timedelta(days=7), t


def fix_cash(d):
    """After Day Close figures have no drawer: no opening cash / Day Close count; cash on hand = their own net cash."""
    if isinstance(d, dict):
        if 'total_remaining_collection' in d:
            d['total_cash_on_hand'] = d.get('total_remaining_collection')
            for k in ('prev_closing_cash', 'extra_opening_cash', 'opening_cash', 'last_day_opening_cash'):
                if k in d:
                    d[k] = 0
            if 'last_day_remaining' in d:
                d['last_day_remaining'] = d.get('total_remaining_collection')
            d['day_status'] = 'After Day Close'
            d['counted_closing_cash'] = None
            d['short_over'] = None
        for v in d.values():
            if isinstance(v, list):
                for x in v:
                    if isinstance(x, dict) and 'total_remaining_collection' in x:
                        fix_cash(x)
    return d


def users_after_close(branch_id, d1, d2):
    from .models import AfterCloseEntry
    from .cashdesk import uname
    from django.contrib.auth import get_user_model
    qs = AfterCloseEntry.objects.filter(action=AfterCloseEntry.CREATE, day_date__range=(d1, d2), model_label__in=_installed)
    if branch_id:
        qs = qs.filter(branch_id=branch_id)
    ids = sorted({u for u in qs.values_list('user_id', flat=True) if u})
    users = {u.pk: u for u in get_user_model().objects.filter(pk__in=ids)}
    return [(i, uname(users.get(i)) or 'User %s' % i) for i in ids]


def _json(resp):
    if resp is None or getattr(resp, 'status_code', 0) != 200 or 'json' not in resp.get('Content-Type', ''):
        return None
    try:
        return json.loads(resp.content)
    except Exception:
        return None


def split_report(view=None, dates=range_dates, section=True):
    """Wrap a report JSON view: normal figures without After Day Close rows (+ after_close_users when section)."""
    def deco(fn):
        @wraps(fn)
        def wrapped(request, *a, **kw):
            try:
                _, branch = _params(request)
                install()
            except Exception as e:
                print('After Day Close report error:', e)
                return fn(request, *a, **kw)
            with report_mode('exclude', branch):
                resp = fn(request, *a, **kw)
            if not section:
                return resp
            try:
                data = _json(resp)
                if not isinstance(data, dict):
                    return resp
                d1, d2 = dates(request)
                users = users_after_close(branch, d1, d2)
                if not users:
                    return resp
                out = []
                for uid, name in users:
                    with report_mode('only', branch, uid):
                        r2 = fn(request, *a, **kw)
                    d = _json(r2)
                    if isinstance(d, dict):
                        out.append({'user_id': uid, 'user_name': name, 'data': fix_cash(d)})
                data['after_close_users'] = out
                return JsonResponse(data)
            except Exception as e:   # a report must never break because of this section
                print('After Day Close section error:', e)
                return resp
        return wrapped
    return deco(view) if view else deco
