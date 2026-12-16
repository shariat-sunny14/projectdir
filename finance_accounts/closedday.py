"""Salary / loan entries changed after their day was closed: the closed day stays as it was counted, the change is counted
on the day it is made, as its own line ('Previous Day Salary / Loan Correction').

Example: a loan of Tk 5000 is given in cash on 07 Dec and 07 Dec is closed. On 08 Dec the loan is edited to Bank Deposit.
* 07 Dec (Day Close, Collection report, ledger) keeps the loan as Cash 5000, exactly as it was when the day was counted.
* 08 Dec gets the correction: Cash +5000 back in (the old state taken out) and Bank -5000 (the new state), on the line
  'Previous Day Salary / Loan Correction'; 08 Dec's cash on hand (cash_on_hands) gets the +5000 as before.
The other way round (bank on 07 Dec, edited to cash on 08 Dec) 08 Dec gets Cash -5000: the cash goes out of today's drawer.

Only when the edit form says 'Ajke taka lenden' (mode 'today'). The default, 'Bhul entry thik' (mode 'fix'), puts a wrong
entry right on its own date and leaves today alone; on an entry that already has corrections it puts the latest one right.

When it applies (ClosedDayCorrection register, one row per change):
* the entry's old state belongs to an earlier day than today, closed or not, also days before Day Close started (the day
  of the cash session it was entered in, else its own date: the rule Day Close uses), or to a closed day; or the new state
  does (a new entry dated into an earlier day); or the entry already has a correction (every later change is one too);
* and the money changed (branch, pay mode, amount, active, ledger lines). A remarks-only edit is not a correction.
Entries made After Day Close (afterclose.py) are left alone: they have their own register.

How the figures follow (no report has to know about the old rows):
* posting.postings() calls apply_postings(): a corrected entry's lines are taken from the register (the state at the close on
  its own date, then for each correction minus the old state and plus the new state on the correction's date), so Day Close,
  carry forward, Cash Session and every account report agree.
* The old Collection report (collection_report/views.py) uses report_total() / report_rows() for salary and loan.
"""
import datetime
from collections import OrderedDict
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from django.db.models.signals import pre_save, post_save, pre_delete, post_delete
from django.utils import timezone

SAL, LOAN = 'hrm.employeesalary', 'loan_management.loantransaction'
# model label: (date field, pay mode field, amount field, posting src)
FIELDS = {SAL: ('payment_date', 'payment_mode', 'net_salary', 'SALARY'),
          LOAN: ('transaction_date', 'payment_method', 'amount', 'LOAN')}
SRC_LABEL = {v[3]: k for k, v in FIELDS.items()}
CORR_TAG = '[Correction of %s] '
CORR_PREFIX = '[Correction of '
CORR_LINE = 'Previous Day Salary / Loan Correction'


def _date(v):
    if isinstance(v, datetime.datetime):
        return timezone.localtime(v).date() if timezone.is_aware(v) else v.date()
    if isinstance(v, datetime.date):
        return v
    if isinstance(v, str) and v:
        try:
            return datetime.date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def _money(v):
    return Decimal(str(v or 0)).quantize(Decimal('0.01'))


def tracked(obj):
    label = obj._meta.label_lower
    if label not in FIELDS:
        return False
    return label != LOAN or getattr(obj, 'loan_type', None) in (1, 2)   # salary deductions ride on the salary row


# ------------------------------------------------------------------ fix / today (chosen on the edit form)
import threading as _threading
_local = _threading.local()
FIX, TODAY = 'fix', 'today'


def set_mode(mode):
    """The salary / loan edit form says what an earlier day's change is (middleware sets it per request):
    'fix'   (default) - a wrong entry is being put right: the change is counted on the entry's own date, today is untouched;
    'today' - money really changes hands today: the change is counted today ('Previous Day Salary / Loan Correction')."""
    _local.mode = TODAY if str(mode or '').lower() == TODAY else (FIX if mode else None)


def mode():
    return getattr(_local, 'mode', None) or FIX


def _fix_chain(label, pk, after):
    """'fix' on an entry that already has corrections: its latest correction is put right instead of adding one."""
    from .models import ClosedDayCorrection
    qs = ClosedDayCorrection.objects.filter(model_label=label, object_pk=str(pk))
    if after is None:
        qs.delete()   # a wrong entry removed: it was never there (on its own date and in its corrections)
        return
    last = qs.order_by('-id').first()
    if last is None:
        return
    if last.before is not None and _key(last.before) == _key(after):
        last.delete()   # put back as it was before that correction: the correction is gone
    else:
        last.after = after
        last.save(update_fields=['after'])


def _after_close():
    from . import stamp
    return stamp.after_close() is not None


# ------------------------------------------------------------------ state of an entry
def _state(obj):
    """The money state of an entry as it is in the database now (its ledger lines from posting.py)."""
    from . import posting as P
    label = obj._meta.label_lower
    df, mf, af, src = FIELDS[label]
    created = getattr(obj, 'ss_created_on', None)
    d = _date(getattr(obj, df, None)) or _date(created)
    branch = getattr(obj, 'payment_branch_id_id', None) or getattr(obj, 'branch_id_id', None)
    org = getattr(obj, 'org_id_id', None)
    lines = []
    if d and branch and org:
        fn = P.src_salary if label == SAL else P.src_loans
        for p in fn(P.Ctx(org, branch, d, d)):
            if str(p.ref) == str(obj.pk):
                lines.append([p.key, str(p.amount), p.party_type or '', p.party_id or 0, p.narration or ''])
    mode = getattr(obj, mf, None)
    try:
        mode = int(mode) if mode not in (None, '') else None
    except (TypeError, ValueError):
        mode = None
    disp = getattr(obj, 'get_%s_display' % mf, None)
    st = dict(date=str(d) if d else None, branch_id=branch, org_id=org, mode=mode, mode_name=(disp() if disp and mode is not None else ''),
              amount=str(_money(getattr(obj, af, 0))), active=bool(getattr(obj, 'is_active', True)), lines=lines,
              user_id=getattr(obj, 'ss_creator_id', None), ts=created.isoformat() if created else None,
              cp=getattr(obj, 'cash_point_ref', None))
    try:
        if label == SAL:
            st.update(name=str(obj.emp_id) if obj.emp_id_id else '', year=obj.salary_year, month=getattr(obj, 'month_name', ''),
                      type=obj.get_salary_type_display() if obj.salary_type else '')
        else:
            st.update(name=str(obj.employee) if obj.employee_id else '', loan_type=obj.loan_type, type=obj.get_loan_type_display())
    except Exception:
        pass
    return st


def _key(st):
    if st is None:
        return None
    return (st.get('branch_id'), st.get('mode'), st.get('amount'), st.get('active'), [tuple(x[:4]) for x in st.get('lines') or []])


def past_day_of(obj):
    """True when the entry's cash belongs to an earlier day than today (the day of its cash session, else its own date),
    whether that day had a Day Close or not (days before Day Close started too), or to a day already closed."""
    from . import cashdesk as CD
    from .models import DayBook
    label = obj._meta.label_lower
    branch = getattr(obj, 'payment_branch_id_id', None) or getattr(obj, 'branch_id_id', None)
    created = getattr(obj, 'ss_created_on', None)
    d = _date(getattr(obj, FIELDS[label][0], None)) or _date(created)
    if not d:
        return False
    if not branch:
        return d < timezone.localdate()
    ts = created or timezone.now()
    if timezone.is_naive(ts):
        ts = timezone.make_aware(ts)
    owner = CD.session_owner(getattr(obj, 'org_id_id', None), branch, d - timedelta(days=CD.SESSION_LOOKBACK_DAYS + 1))
    s = owner(SimpleNamespace(ts=ts, user_id=getattr(obj, 'ss_creator_id', None), cp=getattr(obj, 'cash_point_ref', None)))
    dd = s.date if s else d
    if dd < timezone.localdate():
        return True
    day = CD.branch_day(branch, dd)
    return bool(day and day.status == DayBook.CLOSED)


def closed_day_of(obj):
    """The closed DayBook the entry's cash is counted in (the day of its cash session, else its own date); None if open."""
    from . import cashdesk as CD
    from .models import DayBook
    label = obj._meta.label_lower
    branch = getattr(obj, 'payment_branch_id_id', None) or getattr(obj, 'branch_id_id', None)
    created = getattr(obj, 'ss_created_on', None)
    d = _date(getattr(obj, FIELDS[label][0], None)) or _date(created)
    if not branch or not d:
        return None
    ts = created or timezone.now()
    if timezone.is_naive(ts):
        ts = timezone.make_aware(ts)
    owner = CD.session_owner(getattr(obj, 'org_id_id', None), branch, d - timedelta(days=CD.SESSION_LOOKBACK_DAYS + 1))
    s = owner(SimpleNamespace(ts=ts, user_id=getattr(obj, 'ss_creator_id', None), cp=getattr(obj, 'cash_point_ref', None)))
    day = CD.branch_day(branch, s.date if s else d)
    return day if day and day.status == DayBook.CLOSED else None


def _has_chain(label, pk):
    from .models import ClosedDayCorrection
    return ClosedDayCorrection.objects.filter(model_label=label, object_pk=str(pk)).exists()


# ------------------------------------------------------------------ signals
def _pre_save(sender, instance, **kw):
    instance._fa_cdc = None
    if _after_close():
        return
    try:
        label = sender._meta.label_lower
        if instance.pk:
            old = sender.objects.filter(pk=instance.pk).first()
            if old is not None:
                if tracked(old):
                    instance._fa_cdc = (_state(old), _has_chain(label, old.pk), past_day_of(old))
                else:
                    instance._fa_cdc = (None, False, False)
                return
        instance._fa_cdc = (None, False, False)   # a new entry
    except Exception as e:
        print('closed day correction (pre_save) error:', e)


def _post_save(sender, instance, created=False, **kw):
    info = getattr(instance, '_fa_cdc', None)
    instance._fa_cdc = None
    if info is None or _after_close():
        return
    try:
        before, chained, old_closed = info
        new = sender.objects.filter(pk=instance.pk).first()
        after = _state(new) if new is not None and tracked(new) else None
        if before is None and after is None:
            return
        if mode() != TODAY:
            if chained and _key(before) != _key(after):
                _fix_chain(sender._meta.label_lower, instance.pk, after)
            return   # a wrong entry put right (or a late entry): counted on its own date, today is untouched
        new_closed = after is not None and past_day_of(new)
        if not (chained or old_closed or new_closed):
            return   # the entry and its change are both in a day not closed yet: counted as it is, as before
        if _key(before) == _key(after):
            return   # no money changed (remarks, reference ...)
        _record(sender._meta.label_lower, instance, before, after, 'create' if before is None else 'update')
    except Exception as e:
        print('closed day correction (post_save) error:', e)


def _pre_delete(sender, instance, **kw):
    instance._fa_cdc_del = None
    if _after_close():
        return
    try:
        old = sender.objects.filter(pk=instance.pk).first()
        if old is not None and tracked(old):
            label = sender._meta.label_lower
            if _has_chain(label, old.pk) or past_day_of(old):
                instance._fa_cdc_del = _state(old)
    except Exception as e:
        print('closed day correction (pre_delete) error:', e)


def _post_delete(sender, instance, **kw):
    before = getattr(instance, '_fa_cdc_del', None)
    instance._fa_cdc_del = None
    if before is None or _after_close():
        return
    try:
        if mode() != TODAY:
            _fix_chain(sender._meta.label_lower, instance.pk, None)
            return
        _record(sender._meta.label_lower, instance, before, None, 'delete')
    except Exception as e:
        print('closed day correction (post_delete) error:', e)


def _record(label, instance, before, after, action):
    from .models import ClosedDayCorrection
    st = after or before
    ClosedDayCorrection.objects.create(
        org_id=st.get('org_id'), branch_id=st.get('branch_id'), date=timezone.localdate(), model_label=label,
        object_pk=str(instance.pk), action=action, before=before, after=after,
        user_id=getattr(instance, 'ss_modifier_id', None) or getattr(instance, 'ss_creator_id', None))


def connect():
    from django.apps import apps
    for label in FIELDS:
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        pre_save.connect(_pre_save, sender=model, dispatch_uid='fa_cdc_pre_save_' + label)
        post_save.connect(_post_save, sender=model, dispatch_uid='fa_cdc_post_save_' + label)
        pre_delete.connect(_pre_delete, sender=model, dispatch_uid='fa_cdc_pre_delete_' + label)
        post_delete.connect(_post_delete, sender=model, dispatch_uid='fa_cdc_post_delete_' + label)


# ------------------------------------------------------------------ reading the register
def _chains(org_id, labels):
    """{(label, pk): [(state, date, sign, correction or None)]} of every corrected entry of the organization."""
    from .models import ClosedDayCorrection
    qs = ClosedDayCorrection.objects.filter(model_label__in=labels).order_by('id')
    if org_id:
        qs = qs.filter(org_id=org_id)
    groups = OrderedDict()
    for c in qs:
        groups.setdefault((c.model_label, c.object_pk), []).append(c)
    out = {}
    for k, corrs in groups.items():
        ent = []
        first = corrs[0]
        if first.before:
            ent.append((first.before, _date(first.before.get('date')), 1, None))   # as it was when its day was closed
        for c in corrs:
            if c.before:
                ent.append((c.before, c.date, -1, c))
            if c.after:
                ent.append((c.after, c.date, 1, c))
        out[k] = ent
    return out


def _orig_date(state):
    d = _date(state.get('date'))
    return d.strftime('%d %b %Y') if d else '-'


def apply_postings(ctx, out, sources=None):
    """posting.postings(): the lines of corrected salary / loan entries come from the register (see the module text)."""
    from . import posting as P
    from .models import ClosedDayCorrection
    srcs = [s for s, fn in (('SALARY', P.src_salary), ('LOAN', P.src_loans)) if sources is None or fn in sources]
    if not srcs:
        return out
    labels = [SRC_LABEL[s] for s in srcs]
    if not ClosedDayCorrection.objects.filter(model_label__in=labels).exists():
        return out
    chains = _chains(ctx.org, labels)
    if not chains:
        return out
    drop = {(FIELDS[l][3], str(pk)) for l, pk in chains}
    res = [p for p in out if (p.src, str(p.ref)) not in drop]
    for (label, pk), ent in chains.items():
        src = FIELDS[label][3]
        for st, d, sign, c in ent:
            if not st.get('active', True) or not d or not ctx.in_range(d):
                continue
            b = st.get('branch_id')
            if ctx.branch and (not b or int(b) != ctx.branch):
                continue
            if c is None:
                ts = datetime.datetime.fromisoformat(st['ts']) if st.get('ts') else None
                user, tag = st.get('user_id'), ''
            else:
                ts, user, tag = c.created_on, c.user_id or st.get('user_id'), CORR_TAG % _orig_date(st)
            for key, amt, pt, pid, nar in st.get('lines') or []:
                res.append(P.Posting(d, b, key, P.money(Decimal(str(amt)) * sign), src, str(pk), pt, pid,
                                     (tag + (nar or ''))[:200], user, ts, st.get('cp')))
    return res


def _report_entries(label, org_id, branch_id, d1, d2):
    """[(state, date, sign, correction)] of the corrected entries of a branch in a date range (collection report)."""
    out = []
    for (lab, pk), ent in _chains(org_id, [label]).items():
        for st, d, sign, c in ent:
            if not st.get('active', True) or not d or d < d1 or d > d2:
                continue
            if branch_id and str(st.get('branch_id')) != str(branch_id):
                continue
            out.append((pk, st, d, sign, c))
    return out


def corrected_pks(label, org_id=None):
    from .models import ClosedDayCorrection
    qs = ClosedDayCorrection.objects.filter(model_label=label)
    if org_id:
        qs = qs.filter(org_id=org_id)
    return [int(p) for p in qs.values_list('object_pk', flat=True).distinct() if str(p).isdigit()]


def report_total(label, qs, mode_field, amount_field, modes, d1, d2, org_id, branch_id, loan_type=None):
    """Collection report: SUM of amount_field for the pay modes, with corrected entries counted as the register says."""
    from django.db.models import Sum
    label = label.lower()
    ids = corrected_pks(label, org_id)
    base = qs.exclude(pk__in=ids) if ids else qs
    total = Decimal(str(base.filter(**{mode_field + '__in': modes}).aggregate(s=Sum(amount_field))['s'] or 0))
    if ids:
        d1, d2 = _date(d1), _date(d2)
        ms = {str(m) for m in modes}
        for pk, st, d, sign, c in _report_entries(label, org_id, branch_id, d1, d2):
            if str(st.get('mode')) not in ms:
                continue
            if loan_type is not None and str(st.get('loan_type')) != str(int(loan_type)):
                continue
            total += Decimal(str(st.get('amount') or 0)) * sign
    return float(total)


def report_rows(label, qs, d1, d2, org_id, branch_id):
    """Collection report detail rows: (queryset without the corrected entries, [extra rows from the register])."""
    label = label.lower()
    ids = corrected_pks(label, org_id)
    if not ids:
        return qs, []
    rows = []
    for pk, st, d, sign, c in _report_entries(label, org_id, branch_id or None, _date(d1), _date(d2)):
        typ = st.get('type') or ''
        if c is not None:
            typ = '%s (%s of %s)' % (typ, 'correction: old taken out' if sign < 0 else 'correction: new', _orig_date(st))
        row = dict(id=int(pk), date=d.strftime('%Y-%m-%d'), name=st.get('name') or '', type=typ, pay_mode=st.get('mode_name') or '',
                   amount=float(Decimal(str(st.get('amount') or 0)) * sign), is_correction=c is not None)
        if label == SAL:
            row.update(year=st.get('year'), month=st.get('month') or '')
        rows.append(row)
    return qs.exclude(pk__in=ids), rows


# ------------------------------------------------------------------ billing dashboard / 7-day status
CASH_MODES, BANK_MODES, MOBILE_MODES = (1,), (2, 3, 4, 9), (5, 6, 7, 8)


def salary_loan_totals(org_id, branch_id, d1, d2):
    """Salary paid, loan given and loan repaid of the branch (the payer's branch) in [d1, d2], per pay mode, with the
    previous day corrections counted on the day they were made (same figures as the Collections Report)."""
    from hrm.models import employeesalary
    from loan_management.models import LoanTransaction
    keys = ('salary', 'loan', 'loan_repay')
    out = {'%s_%s' % (k, m): 0.0 for k in keys for m in ('cash', 'bank', 'mobile_banking')}
    if not org_id or not branch_id:
        return out
    d1, d2 = _date(d1), _date(d2 or d1)
    sal = employeesalary.objects.filter(payment_date__range=(d1, d2), org_id=org_id, payment_branch_id=branch_id, is_active=True)
    loan = LoanTransaction.objects.filter(transaction_date__range=(d1, d2), org_id=org_id, payment_branch_id=branch_id, is_active=True)
    sets = (('salary', SAL, sal, 'payment_mode', 'net_salary', None),
            ('loan', LOAN, loan.filter(loan_type=1), 'payment_method', 'amount', 1),
            ('loan_repay', LOAN, loan.filter(loan_type=2), 'payment_method', 'amount', 2))
    for k, label, qs, mf, af, lt in sets:
        for m, modes in (('cash', CASH_MODES), ('bank', BANK_MODES), ('mobile_banking', MOBILE_MODES)):
            try:
                out['%s_%s' % (k, m)] = round(report_total(label, qs, mf, af, modes, d1, d2, org_id, branch_id, lt), 2)
            except Exception as e:
                print('salary / loan totals error:', e)
    return out
