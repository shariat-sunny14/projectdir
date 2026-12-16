"""Cash salary / loan can not be more than the cash in the drawer.

Before a salary (pay mode Cash) or a loan disbursement (pay mode Cash) is saved, the extra cash it takes out of the
drawer is checked against the cash on hand of the payer's branch (payment_branch_id) today, the same figure as
'Total Cash on Hand' in the Collections Report / Day Close (cashpos.cash_position). When it is more, the save is
refused with CashShort (a ValueError): the salary views show it as their error message, and the Cash Gate
middleware turns it into a JSON / page error for the loan screens. Bank, cheque and mobile banking are not checked,
nor loan repayments (cash comes in). On an edit only the increase is checked (new cash out - old cash out).
"""
from decimal import Decimal

from django.db.models.signals import pre_save
from django.utils import timezone

SAL, LOAN = 'hrm.employeesalary', 'loan_management.loantransaction'
CASH = 1


class CashShort(ValueError):
    pass


def _cash_out(obj):
    """(org_id, branch_id, cash taken out of the drawer) of a salary / loan state, or None."""
    if obj is None or not getattr(obj, 'is_active', True):
        return None
    label = obj._meta.label_lower
    if label == SAL:
        mode, amount = getattr(obj, 'payment_mode', None), getattr(obj, 'net_salary', None)
    elif label == LOAN:
        if getattr(obj, 'loan_type', None) != 1:   # only disbursements pay cash out (repayment = cash in)
            return None
        mode, amount = getattr(obj, 'payment_method', None), getattr(obj, 'amount', None)
    else:
        return None
    try:
        if mode is None or int(mode) != CASH:
            return None
    except (TypeError, ValueError):
        return None
    branch = getattr(obj, 'payment_branch_id_id', None) or getattr(obj, 'branch_id_id', None)
    amount = Decimal(str(amount or 0))
    if not branch or amount <= 0:
        return None
    return getattr(obj, 'org_id_id', None), branch, amount


def _money(v):
    return '৳{:,.2f}'.format(float(v))


def _pre_save(sender, instance, **kw):
    from . import stamp
    if stamp.after_close() is not None:
        return   # After Day Close the drawer is not touched (afterclose.py)
    new = _cash_out(instance)
    if not new:
        return
    org_id, branch_id, amount = new
    old_amount = Decimal('0')
    if instance.pk and not instance._state.adding:
        old = _cash_out(sender.objects.filter(pk=instance.pk).first())
        if old and str(old[1]) == str(branch_id):
            old_amount = old[2]
    extra = amount - old_amount
    if extra <= 0:
        return
    try:
        from .cashpos import cash_position
        today = timezone.localdate()
        available = Decimal(str(cash_position(org_id, branch_id, today, today).get('total_cash_on_hand') or 0))
    except Exception as e:   # the check must never stop work because of a report error
        print('cash guard error:', e)
        return
    if extra > available + Decimal('0.005'):
        what = 'বেতন (Salary)' if sender._meta.label_lower == SAL else 'লোন (Loan)'
        try:
            from organizations.models import branchslist
            bname = branchslist.objects.filter(pk=branch_id).values_list('branch_name', flat=True).first() or 'this branch'
        except Exception:
            bname = 'this branch'
        need = (' (আগের %s থেকে বাড়িয়ে %s করছেন)' % (_money(old_amount), _money(amount))) if old_amount else ''
        raise CashShort('ক্যাশে টাকা কম: %s এর ক্যাশ অন হ্যান্ড %s, কিন্তু আপনি %s %s ক্যাশে দিতে চাচ্ছেন%s। '
                        'ব্যাংক / মোবাইল ব্যাংকিং এ দিন, অথবা আগে ড্রয়ারে ক্যাশ যোগ করুন।'
                        % (bname, _money(max(available, Decimal('0'))), what, _money(extra), need))


def connect():
    from django.apps import apps
    for label in (SAL, LOAN):
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        pre_save.connect(_pre_save, sender=model, dispatch_uid='fa_cash_guard_' + label)
