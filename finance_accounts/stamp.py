"""Cash point stamp for the other money forms (expense, collection, supplier / client payment, bank deposit, salary, loan).

The Cash Gate middleware works out the cash point of the request (posted field, else the cash point picked in the page
selector, else the user's open session / default cash point) and keeps it for the length of the request. When one of
these rows is created without a cash point, the column cash_point_ref is filled here, so no form view had to change.
"""
import threading

from django.db.models.signals import pre_save

_local = threading.local()

MODELS = ('item_pos.rent_others_exps', 'item_pos.carrying_cost_payments', 'item_pos.without_invoice_collection',
          'clients_transection.paymentsdtls', 'bank_statement.daily_bank_statement', 'hrm.employeesalary', 'loan_management.loantransaction',
          'local_purchase.local_purchase', 'local_purchase_return.lp_return_details', 'manual_return_receive.manual_return_receive',
          'purchase_order.purchase_order_list', 'po_receive.po_receive_details', 'po_return.po_return_details', 'po_return_receive.po_return_received_details',
          'without_G_R_N_return.grn_return_details', 'credit_management.credit_transactions', 'clients_transection.opening_balance')


def set_current(cp):
    _local.cp = cp or None


def current():
    return getattr(_local, 'cp', None)


# After Day Close: set by the cash gate for one request when an admin works after the branch's Day Close
# (dict org_id, branch_id, day, user_id, view); None otherwise. See afterclose.py.
def set_after_close(ctx):
    _local.after_close = ctx or None
    _local.ac_seen = set()


def after_close():
    return getattr(_local, 'after_close', None)


def ac_seen():
    s = getattr(_local, 'ac_seen', None)
    if s is None:
        s = _local.ac_seen = set()
    return s


def _stamp(sender, instance, **kw):
    if getattr(instance, 'cash_point_ref', 1) is None and current():
        instance.cash_point_ref = current()


def connect():
    from django.apps import apps
    for label in MODELS:
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        pre_save.connect(_stamp, sender=model, dispatch_uid='fa_cp_stamp_' + label)
    from . import afterclose
    afterclose.connect()
    from . import closedday   # salary / loan changed after its day was closed: the change is counted on the day it is made
    closedday.connect()
    from . import cashguard   # cash salary / loan can not be more than the cash on hand
    cashguard.connect()
