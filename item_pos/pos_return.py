"""Item return on the billing form (board / sanitary / grocery / pharmacy / default POS).

A row ticked "Return" on the billing form is saved in invoicedtl_list with is_return=True and a MINUS qty
(item_w_dis minus too, bill discount / VAT share 0). Because of the minus qty every existing calculation that
does rate x qty (receipt, due, cancel/refund screen, collection & sales reports, finance_accounts posting)
already nets the return off the bill, so net bill = sales - return everywhere without touching those modules.

Stock: the returned qty is added back (+) to the store picked on the row at save time. Sold items keep their
old stock flow (board/sanitary at delivery chalan, grocery/pharmacy at save).

Money: if the return is bigger than the sale (net bill below what was collected), the difference is paid back
to the customer as a cash Refund (payment_list collection_mode 3), and cash on hand goes down by it.
"""
from django.db.models import F, Sum

from stock_list.models import in_stock
from bank_statement.models import cash_on_hands


def read_return_flags(post, n):
    """One is_return[] per item row ('1' = return). If the list does not line up with the rows (old page in
    the browser cache) nothing is treated as a return, so a bill is never saved with rows shifted."""
    flags = post.getlist('is_return[]')
    if len(flags) != n:
        return [False] * n
    return [str(f).strip() == '1' for f in flags]


def return_values(qty, w_dis):
    """qty / item discount as saved for a return row: always minus."""
    try:
        q = abs(float(qty or 0))
    except (TypeError, ValueError):
        q = 0.0
    try:
        d = abs(float(w_dis or 0))
    except (TypeError, ValueError):
        d = 0.0
    return -q, -d


def add_back_to_store(item_instance, store_instance, qty, org_instance=None, source_id=None, source_line=None, user=None):
    """in_stock + qty for the store the returned goods go back into (recorded in the stock ledger).
    With source_line (the return row's invdtl_id) the row is synced, so a retry never adds it twice."""
    from stock_list.stock_service import add_movement, sync_line
    qty = abs(float(qty or 0))
    if qty <= 0:
        return
    if source_line:
        sync_line(item_instance, store_instance, qty, source_type='POS_RETURN', source_id=source_id,
                  source_line=source_line, action='RETURN', user=user, org=org_instance)
    else:
        add_movement(item_instance, store_instance, qty, source_type='POS_RETURN', source_id=source_id,
                     action='RETURN', user=user, org=org_instance)


def take_back_from_store(item_instance, store_instance, qty, source_id=None, source_line=None, user=None):
    """Undo add_back_to_store (a return row removed or changed on Post Order Update): in_stock - qty."""
    from stock_list.stock_service import add_movement, sync_line
    qty = abs(float(qty or 0))
    if qty <= 0:
        return
    if source_line:
        # the old code added this row back once: legacy +qty, now it must be 0
        sync_line(item_instance, store_instance, 0, source_type='POS_RETURN', source_id=source_id,
                  source_line=source_line, action='RETURN_UNDO', legacy_qty=qty, user=user)
    else:
        add_movement(item_instance, store_instance, -qty, source_type='POS_RETURN', source_id=source_id,
                     action='RETURN_UNDO', user=user)


def invoice_net_due(invoice):
    """Same formula as the receipt / due screen: net bill - net collection (rounded to taka)."""
    from item_pos.models import invoicedtl_list, payment_list, rent_others_exps
    net_bill = 0.0
    for r in invoicedtl_list.objects.filter(inv_id=invoice).values('qty', 'is_cancel_qty', 'sales_rate', 'item_w_dis', 'gross_dis', 'gross_vat_tax'):
        qty = float(r['qty'] or 0)
        cq = float(r['is_cancel_qty'] or 0)
        if qty == 0:
            continue
        live = (qty - cq) / qty
        net_bill += (qty - cq) * float(r['sales_rate'] or 0) - float(r['item_w_dis'] or 0) * live
        net_bill += float(r['gross_vat_tax'] or 0) * live - float(r['gross_dis'] or 0) * live
    net_bill += float(rent_others_exps.objects.filter(inv_id=invoice, is_buyer=True, is_canceled=False)
                      .aggregate(t=Sum('other_exps_amt'))['t'] or 0)
    pays = {r['collection_mode']: float(r['t'] or 0) for r in
            payment_list.objects.filter(inv_id=invoice).values('collection_mode').annotate(t=Sum('pay_amt'))}
    coll = pays.get('1', 0) + pays.get('2', 0) + pays.get('4', 0) - pays.get('3', 0)
    return round(net_bill - coll, 0)


def refund_if_return_exceeds(invoice, user, org_instance, branch_instance):
    """After the rows and payments of a bill are saved: when the bill has return rows and the customer is
    owed money (due below 0), pay it back in cash as a Refund and take it out of cash on hand.
    Returns the refunded amount (0 when nothing is owed)."""
    from item_pos.models import invoicedtl_list, payment_list
    if not invoicedtl_list.objects.filter(inv_id=invoice, is_return=True).exists():
        return 0
    due = invoice_net_due(invoice)
    if due >= 0:
        return 0
    refund = -due
    payment_list.objects.create(
        inv_id=invoice,
        pay_mode='1',
        collection_mode='3',
        pay_amt=refund,
        given_amt=0,
        change_amt=0,
        remarks='Item return refund',
        descriptions='Item return refund',
        cash_point_ref=getattr(invoice, 'cash_point_ref', None),
        ss_creator=user,
        ss_modifier=user,
    )
    coh, _ = cash_on_hands.objects.get_or_create(org_id=org_instance, branch_id=branch_instance, defaults={'on_hand_cash': 0})
    coh.on_hand_cash = F('on_hand_cash') - refund
    coh.save()
    return refund


MFS_PAY_MODES = ('5', '6', '7', '8')  # bKash, Nagad, Upay, uCash


def cashout_charge_info(invoice):
    """Cash out charge of a bill: (taken with collections, already given back with refunds, still returnable)."""
    from django.db.models import Sum
    from item_pos.models import payment_list
    pays = payment_list.objects.filter(inv_id=invoice)
    taken = pays.filter(collection_mode__in=['1', '2']).aggregate(t=Sum('cashout_charge'))['t'] or 0
    back = pays.filter(collection_mode='3').aggregate(t=Sum('cashout_charge'))['t'] or 0
    return round(taken, 2), round(back, 2), round(max(taken - back, 0), 2)


def cashout_charge_value(pay_mode, raw):
    """Cash out charge for a payment: only for mobile banking pay modes, never minus."""
    if str(pay_mode).strip() not in MFS_PAY_MODES:
        return 0
    try:
        v = float(raw or 0)
    except (TypeError, ValueError):
        return 0
    return round(v, 2) if v > 0 else 0


CARRYING_REFUND_REASON = 'Carrying Cost Refund'


def buyer_carrying_info(invoice):
    """Buyer's carrying cost of a bill: (charged, already refunded, still refundable).

    A carrying cost refund (Refund tab) is saved as a MINUS rent_others_exps row of the bill (is_buyer, is_carrying_cost,
    reason 'Carrying Cost Refund', dated the refund day). Every screen / report that sums the buyer carrying cost of a bill
    (receipt, due, cancel/refund screen, collection & sales reports) then nets it off the bill by itself, the same way an
    item return row does, and the cash itself goes out with the Refund payment row."""
    from item_pos.models import rent_others_exps
    qs = rent_others_exps.objects.filter(inv_id=invoice, is_buyer=True, is_canceled=False)
    charged = qs.filter(other_exps_amt__gt=0).aggregate(t=Sum('other_exps_amt'))['t'] or 0
    back = -(qs.filter(other_exps_amt__lt=0).aggregate(t=Sum('other_exps_amt'))['t'] or 0)
    return round(charged, 2), round(back, 2), round(max(charged - back, 0), 2)


def save_carrying_refund(invoice, amount, user, org_instance, branch_instance, cash_point_ref=None):
    """Write the minus buyer carrying row for a carrying cost refund (see buyer_carrying_info)."""
    from item_pos.models import rent_others_exps
    amount = round(abs(float(amount or 0)), 2)
    if amount <= 0:
        return None
    row = rent_others_exps(
        inv_id=invoice,
        org_id=org_instance,
        branch_id=branch_instance,
        is_seller=False,
        is_buyer=True,
        is_carrying_cost=True,
        other_exps_reason=CARRYING_REFUND_REASON,
        other_exps_amt=-amount,
        ss_creator=user,
        ss_modifier=user,
    )
    row.cash_point_ref = cash_point_ref
    row.save()
    return row
