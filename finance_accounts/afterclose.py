"""After Day Close.

1) Admin after Day Close (is_admin / superuser, the shop owner): once the branch's day is closed, the admin can still do
   every job (bill, due collection, refund, invoice / item cancel, post order update, without-invoice collection, expense,
   carrying cost, supplier / client payment, GRN, purchase, stock reconciliation, store transfer, delivery chalan ...).
   * the entries land on the closed day (today's date, the day that was closed);
   * cash on hand (cash_on_hands) is not touched and the cash limits are lifted: the drawer was already counted;
   * nothing goes into the next day's opening (carry forward is the counted cash of the close);
   * every row the request creates / changes / deletes is written to AfterCloseEntry, so reports show it apart as
     'After Day Close' and the ledger posts its cash to 'Cash after Day Close' (1115), not to the drawer (1110).
   The middleware (CashGateMiddleware) decides when this applies and sets stamp.set_after_close() for the request.

2) Older rule kept below: Non-cash after Day Close (Accounts > Settings).

After a branch's Day Close the cash gate refuses every money entry. When the org turns this setting on, an admin
(is_admin / superuser) may still save a collection or payment on the five screens below, but only when EVERY pay mode
line of the entry is non-cash (2 cheque, 3 debit card, 4 credit card, 5 bKash, 6 Nagad, 7 Upay, 8 uCash, 9 bank deposit).
One Cash line (even split with bKash) refuses the whole entry, so nothing can go into a drawer that is already counted.

The pay mode lines are read here the same way each screen's own view reads them, so the check and the save always see
the same lines. Anything that can not be read (missing / bad pay mode, bad amount) is refused, never let through.
Non-cash entries never touch the cash key, cash_on_hands or the Day Close figures; they land on the date they are saved
(the closed day) and show as 'After Day Close' in bKash / Card Verification.
"""
import json
from datetime import datetime

from django.db.models.signals import post_save, post_delete

from . import stamp
from .models import AccountSettings, DayBook, AfterCloseEntry


# --------------------------------------------------------------------------------------------- admin after Day Close
def is_admin(user):
    return bool(user and getattr(user, 'is_authenticated', False) and (getattr(user, 'is_admin', False) or user.is_superuser))


def closed_day(branch_id):
    """The closed day an after-close entry goes to: today, when the branch's day of today is closed and no older day is left
    open. None otherwise (day still open -> normal entry; day not opened yet -> open it first)."""
    if not branch_id:
        return None
    from .cashdesk import today, unclosed_before, branch_day
    d = today()
    day = branch_day(branch_id, d)
    if day is None or day.status != DayBook.CLOSED or unclosed_before(branch_id, d):
        return None
    return d


def start(user, org_id, branch_id, view_key):
    """Turn After Day Close on for this request (the middleware calls it). True when it applies."""
    d = closed_day(branch_id)
    if d is None:
        return False
    stamp.set_after_close({'org_id': int(org_id) if org_id else None, 'branch_id': int(branch_id), 'day': d,
                           'user_id': getattr(user, 'pk', None), 'view': ('%s.%s' % view_key)[:150]})
    return True


def active():
    return stamp.after_close() is not None


# rows never written to the register: the register itself, cash on hand (kept out on purpose), logins / sessions,
# and this module's own books (Day Close, sessions, journals ...)
SKIP_APPS = {'finance_accounts', 'sessions', 'admin', 'contenttypes', 'auth', 'user_auth', 'django_celery_beat', 'django_celery_results'}
SKIP_MODELS = {'bank_statement.cash_on_hands'}


def _record(instance, action):
    ctx = stamp.after_close()
    if ctx is None:
        return
    meta = instance._meta
    label = meta.label_lower
    if meta.app_label.lower() in SKIP_APPS or label in SKIP_MODELS:
        return
    pk = instance.pk
    if pk is None:
        return
    seen = stamp.ac_seen()
    k = (label, str(pk), action)
    if k in seen or (action == AfterCloseEntry.UPDATE and (label, str(pk), AfterCloseEntry.CREATE) in seen):
        return
    seen.add(k)
    try:
        from django.db import transaction
        with transaction.atomic():   # savepoint: a failed insert never breaks the sale's own transaction
            AfterCloseEntry.objects.create(org_id=ctx['org_id'], branch_id=ctx['branch_id'], day_date=ctx['day'], user_id=ctx['user_id'],
                                           model_label=label, object_pk=str(pk)[:64], action=action, view=ctx['view'])
    except Exception as e:   # the register must never stop a sale
        print('AfterCloseEntry error:', e)


def _on_save(sender, instance, created, raw=False, **kw):
    if not raw:
        _record(instance, AfterCloseEntry.CREATE if created else AfterCloseEntry.UPDATE)


def _on_delete(sender, instance, **kw):
    _record(instance, AfterCloseEntry.DELETE)


def connect():
    post_save.connect(_on_save, dispatch_uid='fa_after_close_save')
    post_delete.connect(_on_delete, dispatch_uid='fa_after_close_delete')
    try:
        from . import acreport   # reports: After Day Close rows split out into their own section
        acreport.install()
    except Exception as e:
        print('After Day Close report install error:', e)


# ledger: postings whose row was created after Day Close (ref = the row's primary key)
SRC_MODEL = {'PAY': 'item_pos.payment_list', 'WOCOLL': 'item_pos.without_invoice_collection', 'CLIENT_PAY': 'clients_transection.paymentsdtls',
             'SUPP_PAY': 'clients_transection.paymentsdtls', 'EXPENSE': 'item_pos.rent_others_exps', 'CARRY_REFUND': 'item_pos.rent_others_exps',
             'CARRY_PAY': 'item_pos.carrying_cost_payments', 'BANK': 'bank_statement.daily_bank_statement', 'HOME': 'bank_statement.daily_bank_statement',
             'SALARY': 'hrm.employeesalary', 'LOAN': 'loan_management.loantransaction', 'SALE': 'item_pos.invoice_list',
             'GRN_RETURN': 'without_G_R_N_return.grn_return_details', 'LP_RETURN': 'local_purchase_return.lp_return_details',
             'LP_RETURN_CANCEL': 'local_purchase_return.lp_return_details', 'SUPP_OPB': 'credit_management.credit_transactions',
             'CLIENT_OPB': 'clients_transection.opening_balance'}
NOT_MARKED = {'DAY_EXTRA', 'DAY_DIFF', 'DAY_OPENADJ', 'JV'}
_LABELS = {}
AFTER_CASH = 'cash.afterclose'
TAG = '[After Day Close] '


def _label(src):
    if src not in _LABELS:
        from django.apps import apps
        try:
            _LABELS[src] = apps.get_model(SRC_MODEL[src])._meta.label_lower
        except (LookupError, KeyError, ValueError):
            _LABELS[src] = SRC_MODEL.get(src, '')
    return _LABELS[src]


def _after(ts, closed_on):
    if not ts or not closed_on:
        return False
    try:
        if isinstance(ts, datetime) and isinstance(closed_on, datetime):
            from django.utils import timezone
            if timezone.is_aware(closed_on) and timezone.is_naive(ts):
                ts = timezone.make_aware(ts)
            elif timezone.is_naive(closed_on) and timezone.is_aware(ts):
                closed_on = timezone.make_aware(closed_on)
            return ts > closed_on
    except Exception:
        return False
    return False


def mark_postings(ctx, out):
    """posting.postings(): mark the lines of entries made after Day Close. Their cash goes to 'cash.afterclose' (account 1115
    'Cash after Day Close'), never to the drawer key 'cash', so Day Close, carry forward and the Cash ledger stay as they were;
    the narration starts with [After Day Close]. Rows found by the register (create); other rows (GRN, local purchase,
    manual return ...) by their time: saved after the close of a closed day that has after-close entries."""
    if not out:
        return out
    qs = AfterCloseEntry.objects.all()
    if ctx.org:
        qs = qs.filter(org_id=ctx.org)
    if ctx.branch:
        qs = qs.filter(branch_id=ctx.branch)
    if ctx.d_from:
        qs = qs.filter(day_date__gte=ctx.d_from)
    if ctx.d_to:
        qs = qs.filter(day_date__lte=ctx.d_to)
    rows = list(qs.values_list('model_label', 'object_pk', 'action', 'branch_id', 'day_date'))
    if not rows:
        return out
    created = {(m, p) for m, p, a, b, d in rows if a == AfterCloseEntry.CREATE}
    days = {(b, d) for m, p, a, b, d in rows}
    closes = {}
    for r in DayBook.objects.filter(branch_id__in={b for b, d in days}, date__in={d for b, d in days}, status=DayBook.CLOSED).values('branch_id', 'date', 'closed_on'):
        k = (int(r['branch_id']), r['date'])
        if r['closed_on'] and (k not in closes or r['closed_on'] < closes[k]):
            closes[k] = r['closed_on']
    res = []
    for p in out:
        hit = False
        if p.src in SRC_MODEL:
            hit = (_label(p.src), str(p.ref)) in created
        elif p.src not in NOT_MARKED and p.branch_id:
            k = (int(p.branch_id), p.date)
            hit = k in closes and _after(p.ts, closes[k])
        if hit:
            p = p._replace(key=AFTER_CASH if p.key == 'cash' else p.key,
                           narration=(TAG + (p.narration or ''))[:200] if not (p.narration or '').startswith(TAG) else p.narration)
        res.append(p)
    return res


def after_close_ids(model_label, org_id=None, branch_id=None, d_from=None, d_to=None, actions=(AfterCloseEntry.CREATE,)):
    """Primary keys (as text) of the rows of one model saved after Day Close (for the reports)."""
    qs = AfterCloseEntry.objects.filter(model_label=model_label, action__in=actions)
    if org_id:
        qs = qs.filter(org_id=org_id)
    if branch_id:
        qs = qs.filter(branch_id=branch_id)
    if d_from:
        qs = qs.filter(day_date__gte=d_from)
    if d_to:
        qs = qs.filter(day_date__lte=d_to)
    return set(qs.values_list('object_pk', flat=True))


# --------------------------------------------------------------------------------------------- older non-cash rule

NONCASH_MODES = {2, 3, 4, 5, 6, 7, 8, 9}

DUE_COLLECTION = ('refund_due_collection.views', 'saveDueCollectionAmountAPI')
REG_CLIENT_COLLECTION = ('reg_client_collections.views', 'saveRegClientDueCollectionAmtAPI')
WITHOUT_INV_COLLECTION = ('reg_client_collections.views', 'saveWithoutInvoiceCollectionAPI')
SUPPLIER_PAYMENT = ('credit_management.views', 'saveSupplierPaymentTransactionAPI')
CLIENT_PAYMENT = ('clients_transection.views', 'saveregClientsPaymentTransactionAPI')
# only new entries; their delete / edit APIs stay locked after Day Close
SCREENS = {DUE_COLLECTION, REG_CLIENT_COLLECTION, WITHOUT_INV_COLLECTION, SUPPLIER_PAYMENT, CLIENT_PAYMENT}

REFUND = '3'   # collection_mode / pay_type 3 = refund (money goes back to the customer): not allowed here

CASH_MSG = ('Today is already closed. After Day Close only a non-cash collection / payment can be saved (Cheque, Card, '
            'bKash, Nagad, Upay, uCash, Bank Deposit). Remove the Cash amount, or pay it fully by another pay mode.')
BAD_MSG = 'Today is already closed. Could not read the pay modes of this entry, so it was not saved. Reload the page and try again.'
ONLY_MSG = 'Today is already closed. After Day Close only a due collection can be saved on this screen.'
REFUND_MSG = 'Today is already closed. A refund can not be saved after Day Close. Reopen the day, or do it tomorrow.'


def _num(v):
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return None


def _mode(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _check(legs):
    """legs: [(raw pay mode, raw amount)]. None when every line with an amount is non-cash, else the reason."""
    n = 0
    for m, a in legs:
        amt = _num(a)
        if amt is None:
            return BAD_MSG
        if amt <= 0:
            continue   # every screen skips empty / 0 lines
        mode = _mode(m)
        if mode is None:
            return BAD_MSG
        if mode not in NONCASH_MODES:
            return CASH_MSG
        n += 1
    return None if n else BAD_MSG


def _form_lines(data, total_field):
    """pm_mode[] / pm_amount[] (new pages), else one pay_mode for the whole amount (old pages)."""
    modes = data.getlist('pm_mode[]')
    if modes:
        amts = data.getlist('pm_amount[]')
        if len(amts) != len(modes):
            return None
        return list(zip(modes, amts))
    return [(data.get('pay_mode'), data.get(total_field))]


def noncash_message(request, key):
    """None when the entry is fully non-cash (and not a refund), else why it can not be saved after Day Close."""
    try:
        if key == DUE_COLLECTION:
            d = request.POST
            if str(d.get('pay_Collection_mode', '')).strip() != '2':   # only due collection (not refund / reward adjust)
                return REFUND_MSG if str(d.get('pay_Collection_mode', '')).strip() == REFUND else ONLY_MSG
            legs = [(d.get('pay_mode'), d.get('total_payment_amt'))]
            modes, amts = d.getlist('extra_pay_mode[]'), d.getlist('extra_pay_amt[]')
            legs += [(m, amts[i] if i < len(amts) else '') for i, m in enumerate(modes)]
            return _check(legs)
        if key == REG_CLIENT_COLLECTION:
            body = json.loads(request.body or b'{}')
            rows = [r for r in (body.get('dueInvoiceData') or []) if isinstance(r, dict) and r.get('inv_id') and (_num(r.get('pay_amt')) or 0) > 0]
            if not rows:
                return BAD_MSG
            first = rows[0]
            if str(first.get('pay_type', '')).strip() == REFUND:
                return REFUND_MSG
            pay_modes = body.get('payModes')
            if pay_modes is None:
                return _check([(first.get('pay_mode'), sum(_num(r.get('pay_amt')) or 0 for r in rows))])
            if not isinstance(pay_modes, list):
                return BAD_MSG
            return _check([(pm.get('pay_mode'), pm.get('amt')) if isinstance(pm, dict) else (None, None) for pm in pay_modes])
        if key == WITHOUT_INV_COLLECTION:
            d = request.POST
            if str(d.get('pay_type', '')).strip() == REFUND:
                return REFUND_MSG
            legs = _form_lines(d, 'collection_amount')
            return _check(legs) if legs is not None else BAD_MSG
        if key in (SUPPLIER_PAYMENT, CLIENT_PAYMENT):
            legs = _form_lines(request.POST, 'pay_amount')
            return _check(legs) if legs is not None else BAD_MSG
    except Exception:
        return BAD_MSG
    return CASH_MSG


def setting_on(org_id):
    return bool(org_id) and AccountSettings.objects.filter(org_id=int(org_id), noncash_after_close=True).exists()


def applies(user, org_id, branch_id, key):
    """True when the gate's refusal may be lifted for a fully non-cash entry: one of the five screens, an admin, the
    setting on, no earlier day left open, and today's day of the branch already closed (or, after midnight, not opened
    yet while the last day is closed)."""
    if key not in SCREENS or not branch_id or not user or not (getattr(user, 'is_admin', False) or user.is_superuser) or not setting_on(org_id):
        return False
    from .cashdesk import today, unclosed_before, branch_day
    d = today()
    if unclosed_before(branch_id, d):
        return False
    day = branch_day(branch_id, d)
    if day is None:
        return DayBook.objects.filter(branch_id=branch_id, status=DayBook.CLOSED, date__lt=d).exists()
    return day.status == DayBook.CLOSED
