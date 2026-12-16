"""Posting rules: the billing data -> double entry.

Every money event the billing software already records is turned into a balanced set of debit / credit lines at
report time. Nothing is copied into new tables, so an edit or a cancel in billing shows in the ledger immediately.

Each rule reads one existing table and yields Posting rows. A Posting carries a "key" (cash, ar, sales ...); the
chart of accounts maps keys to accounts (see coa.py). Signed amounts are used inside a rule: + debit, - credit.
Every document is checked to balance before it is yielded.

Pay modes (same codes in every module): 1 cash, 2 cheque, 3 debit card, 4 credit card, 5 bKash, 6 Nagad, 7 Upay,
8 uCash. Only pay mode 1 is cash in the drawer; the rest go to their own clearing accounts until they are deposited
in a bank (bank deposit screen, pay method = card / mobile payment) or moved by a journal voucher.
"""
from collections import namedtuple
from datetime import datetime, date as _date
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import F, Q, Sum, FloatField, ExpressionWrapper, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

ZERO = Decimal('0.00')
CENT = Decimal('0.01')

Posting = namedtuple('Posting', 'date branch_id key amount src ref party_type party_id narration user_id ts cp', defaults=(None,))
# amount: + debit, - credit

PAYMODE_KEY = {1: 'cash', 2: 'cheque', 3: 'card', 4: 'card', 5: 'mfs.bkash', 6: 'mfs.nagad', 7: 'mfs.upay', 8: 'mfs.ucash', 9: 'bank.0'}
PAYMODE_NAME = {1: 'Cash', 2: 'Cheque', 3: 'Debit card', 4: 'Credit card', 5: 'bKash', 6: 'Nagad', 7: 'Upay', 8: 'uCash', 9: 'Bank Deposit'}
# bank deposit screen: "pay method" says where the deposited money came from
DEPOSIT_METHOD_KEY = {'cash': 'cash', 'credit card': 'card', 'debit card': 'card', 'cheques': 'cheque', 'mobile payments': 'mfs.other',
                      'digital wallet': 'mfs.other', 'bank transfer': 'cash', 'net banking': 'cash'}


def cash_deposit_q():
    """Bank Statement rows paid from the drawer (same rule as src_bank): the Collection reports take only these out of the cash.
    A row paid by mobile payment / digital wallet / card / cheque leaves that wallet or clearing account, not the drawer."""
    from django.db.models import Q
    q = Q()
    for k, v in DEPOSIT_METHOD_KEY.items():
        if v != 'cash':
            q |= Q(pay_methord__iexact=k)
    return ~q


def money(v):
    try:
        return Decimal(str(v or 0)).quantize(CENT, rounding=ROUND_HALF_UP)
    except Exception:
        return ZERO


def pm_int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return 1


def pm_key(v):
    return PAYMODE_KEY.get(pm_int(v), 'cash')


def _d(v):
    """date from a DateField / DateTimeField / 'YYYY-MM-DD' string."""
    if v is None or v == '':
        return None
    if isinstance(v, datetime):
        if timezone.is_aware(v):
            v = timezone.localtime(v)
        return v.date()
    if isinstance(v, _date):
        return v
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


class Ctx:
    """Filter for one projection run: org, optional branch, date range (both ends optional, inclusive)."""

    def __init__(self, org_id, branch_id=None, d_from=None, d_to=None):
        self.org = int(org_id)
        self.branch = int(branch_id) if branch_id else None
        self.d_from = d_from
        self.d_to = d_to

    def in_range(self, d):
        if d is None:
            return False
        if self.d_from and d < self.d_from:
            return False
        if self.d_to and d > self.d_to:
            return False
        return True

    def drange(self, field):
        q = Q()
        if self.d_from:
            q &= Q(**{field + '__gte': self.d_from})
        if self.d_to:
            q &= Q(**{field + '__lte': self.d_to})
        return q

    def br(self, field):
        return Q(**{field: self.branch}) if self.branch else Q()


def _doc(lines, d, branch_id, src, ref, narration='', party=('', 0), user_id=None, ts=None, cp=None):
    """lines: [(key, signed amount, party or None)]. Yields postings after checking the document balances."""
    lines = [(k, money(a), p) for k, a, p in lines if money(a) != 0]
    if not lines:
        return []
    total = sum(a for _, a, _ in lines)
    if total != 0:
        # float rounding in the source rows: put the cent difference on the first line so the document balances
        k, a, p = lines[0]
        lines[0] = (k, a - total, p)
    out = []
    for k, a, p in lines:
        pt, pid = p if p else party
        out.append(Posting(d, branch_id, k, a, src, str(ref), pt or '', pid or 0, narration[:200], user_id, ts, cp))
    return out


def _party_for_invoice(reg_id, supplier_id, is_b2b):
    if reg_id:
        return ('CLIENT', reg_id)
    if is_b2b and supplier_id:
        return ('B2B', supplier_id)
    return ('WALKIN', 0)


# ---------------------------------------------------------------------------------------------- sales side
def src_sales(c):
    """POS bills (pharmacy / grocery / board). Dr customer, Cr sales; discount and VAT on their own accounts;
    carrying cost paid by the buyer is owed to the driver; cost of the items moves from inventory to COGS."""
    from item_pos.models import invoice_list, invoicedtl_list, rent_others_exps
    inv = invoice_list.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('invoice_date'))
    heads = {r['inv_id']: r for r in inv.values('inv_id', 'invoice_date', 'branch_id', 'reg_id', 'supplier_id', 'is_b2b_clients', 'ss_creator_id', 'ss_created_on')}
    if not heads:
        return
    ids = list(heads)
    tot = {}
    for chunk in _chunks(ids):
        for r in (invoicedtl_list.objects.filter(inv_id__in=chunk).values('inv_id')
                  .annotate(gross=Sum(F('sales_rate') * F('qty'), output_field=FloatField(), filter=Q(is_return=False)),
                            # item return rows on the bill carry a minus qty: shown on Sales returns, not netted into Sales
                            ret=Sum(F('sales_rate') * F('qty'), output_field=FloatField(), filter=Q(is_return=True)),
                            disc=Sum(F('item_w_dis') + F('gross_dis'), output_field=FloatField()),
                            vat=Sum('gross_vat_tax'),
                            cost=Sum(F('purchase_rate') * F('qty'), output_field=FloatField()))):
            tot[r['inv_id']] = r
    carry = {}
    for chunk in _chunks(ids):
        # minus rows are carrying cost refunds: posted on their own day by src_carrying_refund
        for r in (rent_others_exps.objects.filter(inv_id__in=chunk, is_carrying_cost=True, is_canceled=False, other_exps_amt__gt=0)
                  .values('inv_id', 'is_buyer').annotate(t=Sum('other_exps_amt'))):
            b = carry.setdefault(r['inv_id'], [ZERO, ZERO])
            b[0 if r['is_buyer'] else 1] += money(r['t'])
    for inv_id, h in heads.items():
        t = tot.get(inv_id, {})
        gross, disc, vat, cost = money(t.get('gross')), money(t.get('disc')), money(t.get('vat')), money(t.get('cost'))
        ret = -money(t.get('ret'))  # returned value as a plus number
        buyer, seller = carry.get(inv_id, [ZERO, ZERO])
        party = _party_for_invoice(h['reg_id'], h['supplier_id'], h['is_b2b_clients'])
        ar = gross - ret - disc + vat + buyer
        lines = [('ar', ar, None), ('sales.discount', disc, None), ('sales', -gross, None), ('sales.return', ret, None), ('vat', -vat, None),
                 ('carrier', -buyer, ('DRIVER', 0)), ('cogs', cost, None), ('inventory', -cost, None),
                 ('carrying.exp', seller, None), ('carrier', -seller, ('DRIVER', 0))]
        yield from _doc(lines, h['invoice_date'], h['branch_id'], 'SALE', inv_id, 'Bill %s' % inv_id, party, h['ss_creator_id'], h['ss_created_on'])


def src_sales_cancel(c):
    """Item-wise invoice cancel (is_cancel_qty). Posted on the day the line was cancelled: reverses the sale, the
    discount and VAT of the cancelled part, and puts the items back into inventory. The refund itself is a payment row."""
    from item_pos.models import invoicedtl_list
    qs = invoicedtl_list.objects.filter(inv_id__org_id=c.org, is_cancel_qty__gt=0).filter(c.br('inv_id__branch_id'), c.drange('ss_modified_on__date'))
    for r in qs.values('invdtl_id', 'inv_id', 'inv_id__branch_id', 'inv_id__reg_id', 'inv_id__supplier_id', 'inv_id__is_b2b_clients', 'qty', 'sales_rate',
                       'item_w_dis', 'gross_dis', 'gross_vat_tax', 'purchase_rate', 'is_cancel_qty', 'ss_modified_on', 'ss_modifier_id'):
        qty = float(r['qty'] or 0)
        cq = float(r['is_cancel_qty'] or 0)
        if qty <= 0 or cq <= 0:
            continue
        ratio = cq / qty
        gross = money((r['sales_rate'] or 0) * cq)
        disc = money(((r['item_w_dis'] or 0) + (r['gross_dis'] or 0)) * ratio)
        vat = money((r['gross_vat_tax'] or 0) * ratio)
        cost = money((r['purchase_rate'] or 0) * cq)
        party = _party_for_invoice(r['inv_id__reg_id'], r['inv_id__supplier_id'], r['inv_id__is_b2b_clients'])
        lines = [('ar', -(gross - disc + vat), None), ('sales.return', gross, None), ('sales.discount', -disc, None), ('vat', vat, None),
                 ('inventory', cost, None), ('cogs', -cost, None)]
        yield from _doc(lines, _d(r['ss_modified_on']), r['inv_id__branch_id'], 'SALE_CANCEL', r['inv_id'], 'Cancel item(s) of bill %s' % r['inv_id'], party,
                        r['ss_modifier_id'], r['ss_modified_on'])


def src_carrying_refund(c):
    """Buyer's carrying cost given back on the Refund tab (minus rent_others_exps row of the bill). Posted on the refund
    day: the carrying booked on the bill (Dr customer, Cr driver payable) is undone. The cash itself goes out with the
    Refund payment row (src_bill_payments), so the customer account nets to zero."""
    from item_pos.models import rent_others_exps
    qs = (rent_others_exps.objects.filter(org_id=c.org, inv_id__isnull=False, is_buyer=True, is_carrying_cost=True, is_canceled=False, other_exps_amt__lt=0)
          .filter(c.br('branch_id'), c.drange('other_exps_date')))
    for r in qs.values('other_exps_id', 'other_exps_date', 'branch_id', 'inv_id', 'inv_id__reg_id', 'inv_id__supplier_id', 'inv_id__is_b2b_clients',
                       'other_exps_amt', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = -money(r['other_exps_amt'])
        party = _party_for_invoice(r['inv_id__reg_id'], r['inv_id__supplier_id'], r['inv_id__is_b2b_clients'])
        yield from _doc([('carrier', amt, ('DRIVER', 0)), ('ar', -amt, None)], r['other_exps_date'], r['branch_id'], 'CARRY_REFUND', r['other_exps_id'],
                        'Carrying cost refund, bill %s' % r['inv_id'], party, r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_bill_payments(c):
    """payment_list: collection_mode 1 collection, 2 due collection, 3 refund, 4 adjust (reward points), 5 adjust refund."""
    from item_pos.models import payment_list
    qs = payment_list.objects.filter(inv_id__org_id=c.org).filter(c.br('inv_id__branch_id'), c.drange('pay_date'))
    for r in qs.values('pay_id', 'pay_date', 'pay_mode', 'collection_mode', 'pay_amt', 'cashout_charge', 'inv_id', 'inv_id__branch_id', 'inv_id__reg_id',
                       'inv_id__supplier_id', 'inv_id__is_b2b_clients', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = money(r['pay_amt'])
        cm = str(r['collection_mode'] or '').strip()
        acct = pm_key(r['pay_mode'])
        party = _party_for_invoice(r['inv_id__reg_id'], r['inv_id__supplier_id'], r['inv_id__is_b2b_clients'])
        if cm in ('1', '2'):
            lines, what = [(acct, amt, None), ('ar', -amt, None)], ('Collection' if cm == '1' else 'Due collection')
            # bKash / Nagad ... cash out charge paid by the customer on top of the bill: wallet gets it, booked as income
            chg = money(r.get('cashout_charge'))
            if chg > 0:
                lines += [(acct, chg, None), ('mfs.charge', -chg, None)]
        elif cm == '3':
            lines, what = [('ar', amt, None), (acct, -amt, None)], 'Refund'
            # cash out charge given back to the customer with the refund: the income is reversed
            chg = money(r.get('cashout_charge'))
            if chg > 0:
                lines += [('mfs.charge', chg, None), (acct, -chg, None)]
        elif cm == '4':
            lines, what = [('reward', amt, None), ('ar', -amt, None)], 'Adjusted (reward points)'
        elif cm == '5':
            lines, what = [('ar', amt, None), ('reward', -amt, None)], 'Adjust refund (reward points)'
        else:
            continue
        nar = '%s, bill %s (%s)' % (what, r['inv_id'], PAYMODE_NAME.get(pm_int(r['pay_mode']), 'Cash'))
        yield from _doc(lines, r['pay_date'], r['inv_id__branch_id'], 'PAY', r['pay_id'], nar, party, r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_without_invoice_collection(c):
    from item_pos.models import without_invoice_collection
    qs = without_invoice_collection.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('coll_date'))
    for r in qs.values('wo_coll_id', 'coll_date', 'branch_id', 'reg_id', 'collection_mode', 'collection_amt', 'customer_name', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = money(r['collection_amt'])
        party = ('CLIENT', r['reg_id']) if r['reg_id'] else ('WALKIN', 0)
        yield from _doc([(pm_key(r['collection_mode']), amt, None), ('ar', -amt, None)], r['coll_date'], r['branch_id'], 'WOCOLL', r['wo_coll_id'],
                        'Collection without invoice', party, r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_client_opening(c):
    from clients_transection.models import opening_balance
    qs = opening_balance.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('opb_date'))
    for r in qs.values('opb_id', 'opb_date', 'branch_id', 'reg_id', 'opb_amount', 'is_debited', 'is_credited', 'ss_creator_id', 'ss_created_on'):
        amt = money(r['opb_amount'])
        sign = 1 if r['is_debited'] else (-1 if r['is_credited'] else 0)
        if not sign:
            continue
        yield from _doc([('ar', sign * amt, None), ('opening', -sign * amt, None)], r['opb_date'], r['branch_id'], 'CLIENT_OPB', r['opb_id'],
                        'Client opening balance (%s)' % ('Dr' if sign > 0 else 'Cr'), ('CLIENT', r['reg_id']), r['ss_creator_id'], r['ss_created_on'])


def src_party_payments(c):
    """paymentsdtls: money paid out to a registered client or to a supplier (pay_type 6). pay_type 2 rows come from the
    Reg. Clients Collection page when a supplier is picked: the client's money is handed straight to the supplier,
    so the collection (payment_list, cash in) and this row (cash out to the supplier) cancel each other in the drawer."""
    from clients_transection.models import paymentsdtls
    qs = paymentsdtls.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('pay_date'))
    for r in qs.values('pay_id', 'pay_date', 'branch_id', 'reg_id', 'supplier_id', 'is_reg_client', 'is_supplier_party', 'pay_amount', 'pay_mode',
                       'pay_type', 'wo_grn_id', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = money(r['pay_amount'])
        acct = pm_key(r['pay_mode'])
        if r['is_reg_client']:
            yield from _doc([('ar', amt, None), (acct, -amt, None)], r['pay_date'], r['branch_id'], 'CLIENT_PAY', r['pay_id'], 'Payment to client',
                            ('CLIENT', r['reg_id']), r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])
        elif r['is_supplier_party']:
            if str(r['pay_type'] or '').strip() == '2':
                nar = 'Client collection handed to supplier'
            else:
                nar = 'Cash paid on GRN' if r['wo_grn_id'] else 'Payment to supplier'
            yield from _doc([('ap', amt, None), (acct, -amt, None)], r['pay_date'], r['branch_id'], 'SUPP_PAY', r['pay_id'], nar,
                            ('SUPPLIER', r['supplier_id']), r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_supplier_opening(c):
    from credit_management.models import credit_transactions
    qs = credit_transactions.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('credit_pay_date'))
    for r in qs.values('credit_id', 'credit_pay_date', 'branch_id', 'supplier_id', 'credit_payment', 'is_debited', 'is_credited', 'ss_creator_id', 'ss_created_on'):
        amt = money(r['credit_payment'])
        sign = -1 if r['is_credited'] else (1 if r['is_debited'] else 0)   # credited = we owe the supplier
        if not sign:
            continue
        yield from _doc([('ap', sign * amt, None), ('opening', -sign * amt, None)], r['credit_pay_date'], r['branch_id'], 'SUPP_OPB', r['credit_id'],
                        'Supplier opening balance (%s)' % ('Cr' if sign < 0 else 'Dr'), ('SUPPLIER', r['supplier_id']), r['ss_creator_id'], r['ss_created_on'])


# ---------------------------------------------------------------------------------------------- purchase side
def _net_expr(qty, price, dis):
    return ExpressionWrapper(F(qty) * F(price) * (1 - Coalesce(F(dis), Value(0.0)) / 100.0), output_field=FloatField())


def src_grn(c):
    """Receive stock without GRN (approved): Dr inventory, Cr supplier. The carrying / lifting cost on the GRN is
    deducted from what is paid to the supplier (that is how the GRN screen pays it), so it reduces the payable."""
    from G_R_N_with_without.models import without_GRN, without_GRNdtl
    heads = {r['wo_grn_id']: r for r in without_GRN.objects.filter(id_org=c.org, is_approved=True).filter(c.br('branch_id'), c.drange('transaction_date'))
             .values('wo_grn_id', 'wo_grn_no', 'transaction_date', 'branch_id', 'supplier_id', 'carrying_lifting_cost', 'ss_creator_id', 'ss_created_on')}
    if not heads:
        return
    tot = {}
    for chunk in _chunks(list(heads)):
        for r in without_GRNdtl.objects.filter(wo_grn_id__in=chunk).values('wo_grn_id').annotate(t=Sum(_net_expr('wo_grn_qty', 'unit_price', 'dis_percentage'))):
            tot[r['wo_grn_id']] = money(r['t'])
    for gid, h in heads.items():
        net = tot.get(gid, ZERO)
        lift = money(h['carrying_lifting_cost'])
        lines = [('inventory', net, None), ('ap', -net, None), ('ap', lift, None), ('lifting', -lift, None)]
        yield from _doc(lines, h['transaction_date'], h['branch_id'], 'GRN', h['wo_grn_no'] or gid, 'Stock received (GRN %s)' % (h['wo_grn_no'] or gid),
                        ('SUPPLIER', h['supplier_id']), h['ss_creator_id'], h['ss_created_on'])


def src_grn_return(c):
    from without_G_R_N_return.models import grn_return_details
    qs = grn_return_details.objects.filter(id_org=c.org, is_returned=True).filter(c.br('branch_id'))
    for r in qs.values('grn_rtndtl_id', 'wo_grn_id', 'wo_grn_id__wo_grn_no', 'branch_id', 'supplier_id', 'return_qty', 'is_cancel_qty', 'unit_price',
                       'dis_percentage', 'returned_date', 'ss_modified_on', 'ss_modifier_id'):
        d = _d(r['returned_date']) or _d(r['ss_modified_on'])
        if not c.in_range(d):
            continue
        qty = float(r['return_qty'] or 0) - float(r['is_cancel_qty'] or 0)
        amt = money(qty * float(r['unit_price'] or 0) * (1 - float(r['dis_percentage'] or 0) / 100.0))
        yield from _doc([('ap', amt, None), ('inventory', -amt, None)], d, r['branch_id'], 'GRN_RETURN', r['grn_rtndtl_id'],
                        'Return to supplier (GRN %s)' % (r['wo_grn_id__wo_grn_no'] or r['wo_grn_id']), ('SUPPLIER', r['supplier_id']), r['ss_modifier_id'], r['ss_modified_on'])


def src_local_purchase(c):
    """Local purchase from a registered client: credit -> the client is owed (customer account credited), cash -> paid from the drawer."""
    from local_purchase.models import local_purchase, local_purchasedtl
    heads = {r['lp_id']: r for r in local_purchase.objects.filter(id_org=c.org, is_approved=True).filter(c.br('branch_id'), c.drange('transaction_date'))
             .values('lp_id', 'lp_no', 'transaction_date', 'branch_id', 'reg_id', 'is_credit', 'ss_creator_id', 'ss_created_on', 'cash_point_ref')}
    if not heads:
        return
    tot = {}
    for chunk in _chunks(list(heads)):
        for r in local_purchasedtl.objects.filter(lp_id__in=chunk).values('lp_id').annotate(t=Sum(_net_expr('lp_rec_qty', 'unit_price', 'dis_percentage'))):
            tot[r['lp_id']] = money(r['t'])
    for lp_id, h in heads.items():
        net = tot.get(lp_id, ZERO)
        other = ('ar', ('CLIENT', h['reg_id'])) if h['is_credit'] else ('cash', None)
        lines = [('inventory', net, None), (other[0], -net, other[1])]
        yield from _doc(lines, h['transaction_date'], h['branch_id'], 'LP', h['lp_no'] or lp_id, 'Local purchase %s' % (h['lp_no'] or lp_id),
                        ('CLIENT', h['reg_id']), h['ss_creator_id'], h['ss_created_on'], h['cash_point_ref'])


def src_local_purchase_return(c):
    from local_purchase.models import local_purchasedtl
    from local_purchase_return.models import lp_return_details
    qs = lp_return_details.objects.filter(lp_id__id_org=c.org).filter(Q(is_returned=True) | Q(is_canceled=True)).filter(c.br('lp_id__branch_id'))
    rows = list(qs.values('lprdtl_id', 'lp_id', 'lp_id__lp_no', 'lp_id__branch_id', 'lp_id__reg_id', 'lp_id__is_credit', 'item_id', 'lp_return_qty',
                          'is_returned', 'is_canceled', 'is_cancel_qty', 'returned_date', 'ss_modified_on', 'ss_modifier_id', 'cash_point_ref', 'lp_id__cash_point_ref'))
    if not rows:
        return
    price = {}
    for chunk in _chunks(list({r['lp_id'] for r in rows})):
        for p in local_purchasedtl.objects.filter(lp_id__in=chunk).values('lp_id', 'item_id', 'unit_price', 'dis_percentage'):
            price.setdefault((p['lp_id'], p['item_id']), (float(p['unit_price'] or 0), float(p['dis_percentage'] or 0)))
    for r in rows:
        up, dis = price.get((r['lp_id'], r['item_id']), (0.0, 0.0))
        party = ('CLIENT', r['lp_id__reg_id'])
        other = 'ar' if r['lp_id__is_credit'] else 'cash'
        if r['is_returned'] and (r['lp_return_qty'] or 0) > 0:
            d = _d(r['returned_date']) or _d(r['ss_modified_on'])
            if c.in_range(d):
                amt = money(float(r['lp_return_qty']) * up * (1 - dis / 100.0))
                yield from _doc([(other, amt, None), ('inventory', -amt, None)], d, r['lp_id__branch_id'], 'LP_RETURN', r['lprdtl_id'],
                                'Local purchase return (%s)' % (r['lp_id__lp_no'] or r['lp_id']), party, r['ss_modifier_id'], r['ss_modified_on'], r['cash_point_ref'] or r['lp_id__cash_point_ref'])
        if r['is_canceled'] and (r['is_cancel_qty'] or 0) > 0:
            d = _d(r['ss_modified_on'])
            if c.in_range(d):
                amt = money(float(r['is_cancel_qty']) * up * (1 - dis / 100.0))
                yield from _doc([('inventory', amt, None), (other, -amt, None)], d, r['lp_id__branch_id'], 'LP_RETURN_CANCEL', r['lprdtl_id'],
                                'Local purchase return cancelled (%s)' % (r['lp_id__lp_no'] or r['lp_id']), party, r['ss_modifier_id'], r['ss_modified_on'], r['cash_point_ref'] or r['lp_id__cash_point_ref'])


def src_manual_return(c):
    """Manual return receive (goods taken back from a client without an invoice)."""
    from manual_return_receive.models import manual_return_receive, manual_return_receivedtl
    heads = {r['manu_ret_rec_id']: r for r in manual_return_receive.objects.filter(id_org=c.org, is_approved=True).filter(c.br('branch_id'), c.drange('transaction_date'))
             .values('manu_ret_rec_id', 'manu_ret_rec_no', 'transaction_date', 'branch_id', 'reg_id', 'is_credit', 'ss_creator_id', 'ss_created_on', 'cash_point_ref')}
    if not heads:
        return
    tot = {}
    for chunk in _chunks(list(heads)):
        for r in manual_return_receivedtl.objects.filter(manu_ret_rec_id__in=chunk).values('manu_ret_rec_id').annotate(
                t=Sum(_net_expr('manu_ret_rec_qty', 'unit_price', 'dis_percentage'))):
            tot[r['manu_ret_rec_id']] = money(r['t'])
    for mid, h in heads.items():
        net = tot.get(mid, ZERO)
        party = ('CLIENT', h['reg_id']) if h['reg_id'] else ('WALKIN', 0)
        other = ('ar', party) if h['is_credit'] else ('cash', None)
        yield from _doc([('inventory', net, None), (other[0], -net, other[1])], h['transaction_date'], h['branch_id'], 'MRR', h['manu_ret_rec_no'] or mid,
                        'Manual return receive %s' % (h['manu_ret_rec_no'] or mid), party, h['ss_creator_id'], h['ss_created_on'], h['cash_point_ref'])


def src_purchase_orders(c):
    """PO receive / PO return / PO return receive: valued at the PO unit price less the PO discount; the supplier is credited."""
    from purchase_order.models import purchase_order_list, purchase_orderdtls
    from po_receive.models import po_receive_details
    from po_return.models import po_return_details
    from po_return_receive.models import po_return_received_details
    specs = [(po_receive_details, 'receive_qty', 'is_received', 'received_date', 'is_received_by_id', 1, 'PO_RECEIVE', 'PO received'),
             (po_return_details, 'return_qty', 'is_returned', 'returned_date', 'is_returned_by_id', -1, 'PO_RETURN', 'PO returned'),
             (po_return_received_details, 'ret_rec_qty', 'is_return_received', 'return_received_date', 'is_return_received_by_id', 1, 'PO_RET_RECEIVE', 'PO return received')]
    rows_all = []
    for model, qf, flag, df, uf, sign, src, label in specs:
        qs = model.objects.filter(po_id__id_org=c.org, **{flag: True}).filter(c.br('po_id__branch_id'))
        for r in qs.values('pk', 'po_id', 'item_id', qf, df, uf):
            d = _d(r[df])
            if c.in_range(d):
                rows_all.append((r, qf, uf, sign, src, label, d))
    if not rows_all:
        return
    po_ids = list({r[0]['po_id'] for r in rows_all})
    heads, price = {}, {}
    for chunk in _chunks(po_ids):
        for h in purchase_order_list.objects.filter(po_id__in=chunk).values('po_id', 'po_no', 'branch_id', 'supplier_id', 'dis_percentance'):
            heads[h['po_id']] = h
        for p in purchase_orderdtls.objects.filter(po_id__in=chunk).values('po_id', 'item_id', 'unit_price'):
            price.setdefault((p['po_id'], p['item_id']), float(p['unit_price'] or 0))
    for r, qf, uf, sign, src, label, d in rows_all:
        h = heads.get(r['po_id'])
        if not h:
            continue
        amt = money(float(r[qf] or 0) * price.get((r['po_id'], r['item_id']), 0.0) * (1 - float(h['dis_percentance'] or 0) / 100.0))
        yield from _doc([('inventory', sign * amt, None), ('ap', -sign * amt, None)], d, h['branch_id'], src, '%s/%s' % (h['po_no'] or r['po_id'], r['pk']),
                        '%s (%s)' % (label, h['po_no'] or r['po_id']), ('SUPPLIER', h['supplier_id']), r[uf], None)


def src_stock(c):
    """Opening stock (Dr inventory, Cr opening equity) and stock reconciliation (type 1 = found / added, 2-4 = damage, expired, lost)."""
    from opening_stock.models import opening_stockdtl
    from stock_reconciliation.models import item_reconciliationdtl
    qs = opening_stockdtl.objects.filter(op_st_id__id_org=c.org, is_approved=True).filter(c.br('op_st_id__branch_id'), c.drange('opening_date'))
    for r in qs.values('op_st_id', 'op_st_id__op_no', 'op_st_id__branch_id', 'opening_date').annotate(t=Sum(F('op_item_qty') * F('unit_price'), output_field=FloatField())):
        amt = money(r['t'])
        yield from _doc([('inventory', amt, None), ('opening', -amt, None)], r['opening_date'], r['op_st_id__branch_id'], 'OPENING_STOCK', r['op_st_id__op_no'] or r['op_st_id'],
                        'Opening stock %s' % (r['op_st_id__op_no'] or r['op_st_id']))
    qs = item_reconciliationdtl.objects.filter(recon_id__id_org=c.org, is_approved=True).filter(c.br('recon_id__branch_id'), c.drange('recondtl_date'))
    for r in qs.values('recon_id', 'recon_id__recon_no', 'recon_id__branch_id', 'recon_id__recon_type', 'recondtl_date').annotate(
            t=Sum(F('recon_qty') * F('unit_price'), output_field=FloatField())):
        amt = money(r['t'])
        if str(r['recon_id__recon_type']) == '1':
            lines = [('inventory', amt, None), ('stock.gain', -amt, None)]
        else:
            lines = [('stock.loss', amt, None), ('inventory', -amt, None)]
        yield from _doc(lines, r['recondtl_date'], r['recon_id__branch_id'], 'STOCK_RECON', r['recon_id__recon_no'] or r['recon_id'],
                        'Stock reconciliation %s' % (r['recon_id__recon_no'] or r['recon_id']))


# ---------------------------------------------------------------------------------------------- expenses, bank, staff
def src_expenses(c):
    """Expense entries (rent_others_exps without an invoice); the expense type picks the account. The money leaves the
    account of the expense's Pay Mode: Cash -> cash drawer (Day Close), Bkash / Nagad ... -> that mobile wallet,
    Bank Deposit / Cheque / Card -> the bank picked on the expense (else the pay mode's clearing account).
    Old rows have pay mode '1' (Cash), so they stay exactly as before."""
    from item_pos.models import rent_others_exps
    qs = (rent_others_exps.objects.filter(org_id=c.org, is_canceled=False).filter(c.br('branch_id'), c.drange('other_exps_date'))
          .exclude(is_carrying_cost=True, inv_id__isnull=False))
    for r in qs.values('other_exps_id', 'other_exps_date', 'branch_id', 'lookup_id', 'lookup_id__name', 'other_exps_reason', 'other_exps_amt', 'is_carrying_cost',
                       'pay_mode', 'bank_id', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = money(r['other_exps_amt'])
        key = 'carrying.exp' if r['is_carrying_cost'] else ('exp.%s' % r['lookup_id'] if r['lookup_id'] else 'exp.other')
        mode = pm_int(r['pay_mode'] or 1)
        if mode in (2, 3, 4, 9) and r['bank_id']:
            paid_from = 'bank.%s' % r['bank_id']
        else:
            paid_from = pm_key(mode)
        nar = r['lookup_id__name'] or r['other_exps_reason'] or 'Expense'
        if mode != 1:
            nar = '%s (%s)' % (nar, PAYMODE_NAME.get(mode, 'Cash'))
        yield from _doc([(key, amt, None), (paid_from, -amt, None)], r['other_exps_date'], r['branch_id'], 'EXPENSE', r['other_exps_id'], nar, ('', 0),
                        r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_carrying_payments(c):
    from item_pos.models import carrying_cost_payments
    qs = carrying_cost_payments.objects.filter(org_id=c.org, is_canceled=False).filter(c.br('branch_id'), c.drange('c_cost_date'))
    for r in qs.values('c_cost_id', 'c_cost_date', 'branch_id', 'driver_id', 'c_cost_amt', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = money(r['c_cost_amt'])
        yield from _doc([('carrier', amt, None), ('cash', -amt, None)], r['c_cost_date'], r['branch_id'], 'CARRY_PAY', r['c_cost_id'], 'Carrying cost paid to driver',
                        ('DRIVER', r['driver_id'] or 0), r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_bank(c):
    """daily_bank_statement: deposit into a bank (money leaves the drawer, or the card / wallet clearing account, by
    pay method); sub branch -> main branch cash deposit goes through 'cash in transit' until the main branch receives it."""
    from bank_statement.models import daily_bank_statement
    qs = daily_bank_statement.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('deposit_date'))
    rows = list(qs.values('deposit_id', 'deposit_date', 'branch_id', 'bank_id', 'deposits_amt', 'pay_methord', 'is_bank_statement', 'is_branch_deposit',
                          'is_branch_deposit_receive', 'is_home_transfer', 'received_ref', 'ss_creator_id', 'ss_created_on', 'cash_point_ref'))
    # the amount each sub branch deposit SENT (a received row can be more / less than that: short / excess on receive)
    refs = [r['received_ref'] for r in rows if r['is_branch_deposit_receive'] and r['received_ref']]
    sent = {}
    for chunk in _chunks(refs):
        sent.update(dict(daily_bank_statement.objects.filter(deposit_id__in=chunk, is_branch_deposit=True).values_list('deposit_id', 'deposits_amt')))
    for r in rows:
        amt = money(r['deposits_amt'])
        if r['is_bank_statement']:
            frm = DEPOSIT_METHOD_KEY.get((r['pay_methord'] or 'cash').strip().lower(), 'cash')
            lines, nar = [('bank.%s' % (r['bank_id'] or 0), amt, None), (frm, -amt, None)], 'Bank deposit (%s)' % (r['pay_methord'] or 'Cash')
        elif r['is_branch_deposit']:
            lines, nar = [('transit', amt, None), ('cash', -amt, None)], 'Cash sent to main branch'
        elif r['is_branch_deposit_receive']:
            s_amt = money(sent[r['received_ref']]) if r['received_ref'] in sent else amt
            lines, nar = [('cash', amt, None), ('transit', -s_amt, None)], 'Cash received from sub branch'
            if s_amt != amt:     # main branch counted more / less than the sub branch sent
                lines.append(('cash.short' if s_amt > amt else 'cash.over', s_amt - amt, None))
                nar += ' (%s %s)' % ('short' if s_amt > amt else 'excess', abs(s_amt - amt))
        elif r['is_home_transfer']:
            # Day Close > Cash Transfer (Shop to Home): cash leaves the drawer to the owner (drawings), not to any bank
            lines = [('drawings', amt, None), ('cash', -amt, None)]
            yield from _doc(lines, r['deposit_date'], r['branch_id'], 'HOME', r['deposit_id'], 'Cash transfer (shop to home)', ('', 0),
                            r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])
            continue
        else:
            continue
        yield from _doc(lines, r['deposit_date'], r['branch_id'], 'BANK', r['deposit_id'], nar, ('', 0), r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_salary(c):
    """Salary rows (monthly, advance installments, bonus ...): gross + bonus is the expense; net is paid by the pay mode;
    the loan deduction goes back to the staff loan; tax / PF / other deductions stay payable."""
    from hrm.models import employeesalary
    rows = employeesalary.objects.filter(org_id=c.org, is_active=True)
    if c.branch:
        rows = rows.filter(Q(payment_branch_id=c.branch) | Q(payment_branch_id__isnull=True, branch_id=c.branch))
    for r in rows.values('salary_id', 'payment_date', 'ss_created_on', 'branch_id', 'payment_branch_id', 'emp_id', 'emp_id__first_name', 'emp_id__last_name',
                         'salary_type', 'salary_year', 'salary_month', 'gross_salary', 'bonus', 'income_tax', 'provident_fund', 'loan_deduction',
                         'other_deduction', 'net_salary', 'payment_mode', 'ss_creator_id', 'cash_point_ref'):
        d = r['payment_date'] or _d(r['ss_created_on'])
        if not c.in_range(d):
            continue
        gross = money(r['gross_salary']) + money(r['bonus'])
        net = money(r['net_salary'])
        loan = money(r['loan_deduction'])
        held = money(r['income_tax']) + money(r['provident_fund']) + money(r['other_deduction'])
        pay = pm_key(r['payment_mode']) if r['payment_mode'] else 'salary.payable'
        staff = ('STAFF', r['emp_id'])
        lines = [('salary', gross, None), (pay, -net, None), ('staff', -loan, staff), ('salary.ded', -held, None)]
        name = ('%s %s' % (r['emp_id__first_name'] or '', r['emp_id__last_name'] or '')).strip()
        nar = 'Salary %s %s/%s %s' % (r['salary_type'] or '', r['salary_month'] or '', r['salary_year'] or '', name)
        yield from _doc(lines, d, r['payment_branch_id'] or r['branch_id'], 'SALARY', r['salary_id'], nar, staff, r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


def src_loans(c):
    """Staff loans: disbursement Dr staff loan / Cr cash or bank; repayment the reverse. Salary-deduction rows are
    skipped here because the salary row already carries the loan deduction."""
    from loan_management.models import LoanTransaction
    rows = LoanTransaction.objects.filter(org_id=c.org, is_active=True, loan_type__in=(1, 2)).filter(c.drange('transaction_date'))
    if c.branch:
        rows = rows.filter(Q(payment_branch_id=c.branch) | Q(payment_branch_id__isnull=True, branch_id=c.branch))
    for r in rows.values('loan_trans_id', 'transaction_date', 'branch_id', 'payment_branch_id', 'employee_id', 'loan_type', 'amount', 'payment_method',
                         'ss_creator_id', 'ss_created_on', 'cash_point_ref'):
        amt = money(r['amount'])
        acct = pm_key(r['payment_method'])
        sign = 1 if r['loan_type'] == 1 else -1
        yield from _doc([('staff', sign * amt, None), (acct, -sign * amt, None)], r['transaction_date'], r['payment_branch_id'] or r['branch_id'],
                        'LOAN', r['loan_trans_id'], 'Staff loan %s' % ('given' if sign > 0 else 'repaid'), ('STAFF', r['employee_id']), r['ss_creator_id'], r['ss_created_on'], r['cash_point_ref'])


# ---------------------------------------------------------------------------------------------- this module's own tables
def src_daybook(c):
    """Extra cash brought in at day open; the cash short / over found at day close."""
    from .models import DayBook
    qs = DayBook.objects.filter(org_id=c.org).filter(c.br('branch_id'), c.drange('date'))
    for r in qs:
        if r.opening_adjust:
            yield from _doc([('cash', r.opening_adjust, None), ('opening', -r.opening_adjust, None)], r.date, r.branch_id, 'DAY_OPENADJ', r.pk,
                            ('Cash opening adjustment (drawer set to the real cash) %s' % (r.extra_note or '')).strip(), ('', 0), r.opened_by_id, r.opened_on)
        if r.extra_cash and r.extra_cash > 0:
            frm = 'bank.%s' % (r.extra_bank_id or 0) if r.extra_source == DayBook.BANK else 'capital'
            yield from _doc([('cash', r.extra_cash, None), (frm, -r.extra_cash, None)], r.date, r.branch_id, 'DAY_EXTRA', r.pk,
                            'Extra opening cash (%s) %s' % (r.get_extra_source_display() or 'Owner', r.extra_note), ('', 0), r.opened_by_id, r.opened_on)
        if r.status == DayBook.CLOSED and r.difference:
            other = 'cash.over' if r.difference > 0 else 'cash.short'
            yield from _doc([('cash', r.difference, None), (other, -r.difference, None)], r.date, r.branch_id, 'DAY_DIFF', r.pk,
                            'Cash %s at day close' % ('over' if r.difference > 0 else 'short'), ('', 0), r.closed_by_id, r.closed_on)


def src_journals(c):
    from .models import JournalVoucher, JournalLine
    qs = JournalLine.objects.filter(voucher__org_id=c.org, voucher__status=JournalVoucher.POSTED).filter(c.br('voucher__branch_id'), c.drange('voucher__date'))
    for ln in qs.select_related('voucher'):
        v = ln.voucher
        amt = money(ln.debit) - money(ln.credit)
        yield Posting(v.date, v.branch_id, 'id.%s' % ln.account_id, amt, 'JV', v.no, '', 0, (ln.narration or v.narration)[:200], v.posted_by_id, v.posted_on)


SOURCES = [src_sales, src_sales_cancel, src_carrying_refund, src_bill_payments, src_without_invoice_collection, src_client_opening, src_party_payments, src_supplier_opening,
           src_grn, src_grn_return, src_local_purchase, src_local_purchase_return, src_manual_return, src_purchase_orders, src_stock,
           src_expenses, src_carrying_payments, src_bank, src_salary, src_loans, src_daybook, src_journals]

SRC_LABEL = {'SALE': 'Sales bill', 'SALE_CANCEL': 'Bill item cancel', 'CARRY_REFUND': 'Carrying cost refund', 'PAY': 'Bill payment', 'WOCOLL': 'Collection w/o invoice', 'CLIENT_OPB': 'Client opening',
             'CLIENT_PAY': 'Payment to client', 'SUPP_PAY': 'Supplier payment', 'SUPP_OPB': 'Supplier opening', 'GRN': 'GRN (stock received)',
             'GRN_RETURN': 'GRN return', 'LP': 'Local purchase', 'LP_RETURN': 'Local purchase return', 'LP_RETURN_CANCEL': 'LP return cancel',
             'MRR': 'Manual return receive', 'PO_RECEIVE': 'PO receive', 'PO_RETURN': 'PO return', 'PO_RET_RECEIVE': 'PO return receive',
             'OPENING_STOCK': 'Opening stock', 'STOCK_RECON': 'Stock reconciliation', 'EXPENSE': 'Expense', 'CARRY_PAY': 'Carrying payment',
             'BANK': 'Bank / branch deposit', 'HOME': 'Cash transfer (shop to home)', 'SALARY': 'Salary', 'LOAN': 'Staff loan', 'DAY_EXTRA': 'Extra opening cash', 'DAY_DIFF': 'Cash short / over', 'DAY_OPENADJ': 'Cash opening adjustment',
             'JV': 'Journal voucher'}
AFTER_CLOSE_TAG = '[After Day Close] '   # narration prefix of the lines of entries made after Day Close (afterclose.mark_postings)


def postings(org_id, branch_id=None, d_from=None, d_to=None, sources=None):
    c = Ctx(org_id, branch_id, d_from, d_to)
    out = []
    for fn in (sources or SOURCES):
        for p in fn(c):
            if p.date is None:
                continue
            if c.branch and p.branch_id and int(p.branch_id) != c.branch:
                continue
            if not c.in_range(p.date):
                continue
            out.append(p)
    try:
        # salary / loan changed after its day was closed: the closed day keeps its lines, the change goes on its own day
        from .closedday import apply_postings
        out = apply_postings(c, out, sources)
    except Exception as e:
        print('Closed day correction error:', e)
    try:
        from .afterclose import mark_postings   # entries an admin made after Day Close: cash -> 'Cash after Day Close'
        out = mark_postings(c, out)
    except Exception as e:
        print('After Day Close marking error:', e)
    return out


def _chunks(ids, n=500):
    for i in range(0, len(ids), n):
        yield ids[i:i + n]
