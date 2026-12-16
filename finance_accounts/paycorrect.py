"""Billing Service > Payment Correction.

Changes the pay mode and / or amount of a bill payment (item_pos.payment_list: Collection or Due collection) that was taken
by mistake, e.g. cash entered but the customer paid by bKash, or 500 typed instead of 50.

Rules
- A payment of any day from the first Day Close day of the branch on (today or earlier, the day closed or not).
  A payment counts in the day of the cash session it was taken in (the same rule Day Close uses).
- Only Collection (1) and Due collection (2). Refunds and reward point adjustments are not changed here.
- The amount must stay above 0 and the bill can not be paid more than its total. Making a bill due needs due to be allowed.
- Every change is saved in PaymentCorrection (fa_payment_correction): who, when, old and new values, reason.

Why the books stay right
- The ledger, Day Close, Cash Session and every report read payment_list as it is now (posting.py), so they follow the change
  by themselves.
- Day not closed yet: the cash part of the change is added to / taken from that day's cash_on_hands row (the old figure is not
  worked out from payment_list; each screen adds to it when it saves). The Day Close count later checks it.
- Day already closed: no need to open and close it by hand. The counted Cash on Hand is what was really in the drawer, so it
  stays (the next days keep opening with it and cash_on_hands stays as the close set it). The day's book figures (cash in / out,
  expected) are worked out again and the short / over becomes counted - new expected, so the ledger cash still equals the count.
  E.g. cash entered but paid by bKash: the day was Tk X short; after the correction it is not.
- The counter (cash session) the payment belongs to is worked out again too (a counter closed with the Day Close keeps
  counted = book; a counter counted on its own keeps its count, its difference follows).
- A bKash / card verification tick of the payment is taken back, as the payment it checked is not the same any more.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F, Sum
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone

from . import cashdesk as CD
from .cashdesk import RuleError
from .models import DayBook, CashSession, NonCashCheck, PaymentCorrection
from .posting import money, ZERO, PAYMODE_NAME, postings, src_bill_payments

PAGE_LINK = '/payment_correction/'
PAGE_TITLE = 'Payment Correction'
PAGE_ABOUT = ('Change or delete a payment taken by mistake. Change the pay mode or the amount of a payment (for example cash entered but the customer paid by bKash), of today or an earlier day. '
              'When the day is already closed, its Day Close figures (book cash and short / over) are put right here; no need to reopen it. '
              'Every change is saved with who changed it, when, and the old and new values.')
CORRECTABLE = ('1', '2')                      # payment_list.collection_mode: 1 collection, 2 due collection
CM_NAME = {'1': 'Collection', '2': 'Due collection'}
MODES = [(str(k), v) for k, v in PAYMODE_NAME.items()]
MFS = ('5', '6', '7', '8')                    # bKash, Nagad, Upay, uCash: may carry a cash out charge
DETAIL_FIELDS = ('card_info', 'pay_mob_number', 'pay_reference', 'bank_name')
TOL = Decimal('0.01')


DELETED = 'DEL'                               # PaymentCorrection.new_pay_mode of a deleted payment


def mode_name(m):
    if str(m or '').strip() == DELETED:
        return 'Deleted'
    return dict(MODES).get(str(m or '').strip(), str(m or '-'))


def _cash_part(mode, amt, charge):
    """Cash that went into the drawer with a collection row."""
    return (amt + charge) if str(mode).strip() in ('1', '') else ZERO


def invoice_due(inv_id):
    """What the customer still owes on a bill, the same way the ledger works it out (posting.py): bill total
    (items - discount + VAT - cancelled part + buyer carrying cost) minus collections, plus refunds."""
    from item_pos.models import invoicedtl_list, rent_others_exps, payment_list
    net = 0.0
    for r in invoicedtl_list.objects.filter(inv_id=inv_id).values('qty', 'sales_rate', 'item_w_dis', 'gross_dis', 'gross_vat_tax', 'is_cancel_qty'):
        qty, rate = float(r['qty'] or 0), float(r['sales_rate'] or 0)
        disc = float(r['item_w_dis'] or 0) + float(r['gross_dis'] or 0)
        vat = float(r['gross_vat_tax'] or 0)
        line = rate * qty - disc + vat
        cq = float(r['is_cancel_qty'] or 0)
        if qty > 0 and cq > 0:
            ratio = cq / qty
            line -= rate * cq - disc * ratio + vat * ratio
        net += line
    carry = (rent_others_exps.objects.filter(inv_id=inv_id, is_buyer=True, is_carrying_cost=True, is_canceled=False)
             .aggregate(t=Sum('other_exps_amt'))['t'] or 0)
    paid = ZERO
    for r in payment_list.objects.filter(inv_id=inv_id).values('collection_mode').annotate(t=Sum('pay_amt')):
        cm = str(r['collection_mode'] or '').strip()
        if cm in ('1', '2', '4'):
            paid += money(r['t'])
        elif cm in ('3', '5'):
            paid -= money(r['t'])
    return money(net + float(carry)) - paid


# ------------------------------------------------------------------ locks
def _owners(org_id, branch_id, d):
    """{pay_id: CashSession or None} for the bill payments of the day: the counter each one belongs to (same rule as Day Close)."""
    owner = CD.session_owner(org_id, branch_id, d - timedelta(days=CD.SESSION_LOOKBACK_DAYS + 1))
    out = {}
    for p in postings(org_id, branch_id, d, d, sources=[src_bill_payments]):
        if p.src == 'PAY' and p.ref not in out:
            out[p.ref] = owner(p)
    return out


def first_day(branch_id):
    return DayBook.objects.filter(branch_id=branch_id).order_by('date').values_list('date', flat=True).first()


def day_note(branch_id, d):
    """Information line for a closed day (None when the day is open or has no Day Close)."""
    day = CD.branch_day(branch_id, d)
    if day and day.status == DayBook.CLOSED:
        return ('Day Close of %s is done. A change here also puts that Day Close right (book cash and short / over); the counted Cash on Hand '
                'stays, as it is the cash that was really in the drawer.' % d.strftime('%d %b %Y'))
    return None


def drawer_day(pay_date, session):
    """The day whose drawer the payment is in: the day of its cash session, else its own date (as Day Close counts it)."""
    return session.date if session is not None else pay_date


def pay_lock(pay_date, branch_id, session, first=None):
    """Why this payment can not be corrected (None when it can)."""
    d = drawer_day(pay_date, session)
    if d > CD.today():
        return 'This payment is dated later than today.'
    first = first if first is not None else first_day(branch_id)
    if not first or min(d, pay_date) < first:
        return 'Payments from before the first Day Close of the branch (%s) can not be corrected here.' % (first.strftime('%d %b %Y') if first else '-')
    return None


def _refresh_session(s):
    """Save the counter's figures again after the payment changed (an open or not yet accepted counter is worked out live)."""
    if s is None or s.status != CashSession.REVIEWED:
        return
    s = CashSession.objects.select_for_update().get(pk=s.pk)
    f = CD.session_figures(s)
    with_day = (s.note or '').startswith('Closed with Day Close')
    CD._apply_figures(s, f)
    if with_day:
        s.counted, s.difference = f['expected'], ZERO
    s.save(update_fields=['cash_in', 'cash_out', 'expected', 'counted', 'difference', 'noncash'])


def _refresh_day(day):
    """A closed day after one of its payments changed: book figures again, counted stays, short / over = counted - expected."""
    day = DayBook.objects.select_for_update().get(pk=day.pk)
    old = dict(expected=str(day.expected), difference=str(day.difference))
    sm = CD.day_summary(day)
    day.cash_in, day.cash_out, day.expected = sm['cash_in'], sm['cash_out'], sm['expected']
    day.difference = money(day.counted) - sm['expected']
    day.save(update_fields=['cash_in', 'cash_out', 'expected', 'difference'])
    return dict(date=str(day.date), old_expected=old['expected'], new_expected=str(day.expected), counted=str(day.counted),
                old_difference=old['difference'], new_difference=str(day.difference))


# ------------------------------------------------------------------ the change
@transaction.atomic
def correct(user, org_id, branch_id, pay_id, new_mode, new_amt, new_charge='0', detail=None, reason=''):
    from item_pos.models import payment_list
    from item_pos.pos_return import cashout_charge_value
    pay = (payment_list.objects.select_for_update(of=('self',)).select_related(   # PostgreSQL: lock only the payment row (nullable joins can not be locked)
           'inv_id', 'inv_id__org_id', 'inv_id__branch_id')
           .filter(pk=pay_id, inv_id__org_id=org_id).first())
    if not pay or not pay.inv_id:
        raise RuleError('Payment not found.')
    inv = pay.inv_id
    if branch_id and inv.branch_id_id != int(branch_id):
        raise RuleError('This payment is not of your branch.')
    cm = str(pay.collection_mode or '').strip()
    if cm not in CORRECTABLE:
        raise RuleError('Only a Collection or Due collection can be corrected here (not a refund or reward point adjustment).')
    if inv.is_cancel:
        raise RuleError('Bill %s is cancelled. Its payments can not be changed.' % (inv.inv_no or inv.pk))

    sess = _owners(org_id, inv.branch_id_id, pay.pay_date).get(str(pay.pk))
    msg = pay_lock(pay.pay_date, inv.branch_id_id, sess)
    if msg:
        raise RuleError(msg)

    new_mode = str(new_mode or '').strip()
    if new_mode not in dict(MODES):
        raise RuleError('Choose the pay mode.')
    try:
        amt = money(Decimal(str(new_amt).replace(',', '').strip()))
    except Exception:
        raise RuleError('Type the amount as a number.')
    if amt <= 0:
        raise RuleError('Amount must be more than 0.')
    charge = money(cashout_charge_value(new_mode, new_charge))
    reason = (reason or '').strip()
    if len(reason) < 5:
        raise RuleError('Write why the payment is changed (at least 5 characters).')

    old_mode = str(pay.pay_mode or '').strip() or '1'
    old_amt, old_charge = money(pay.pay_amt), money(pay.cashout_charge)
    detail = detail or {}
    old_detail = {f: getattr(pay, f) or '' for f in DETAIL_FIELDS}
    new_detail = {f: '' if new_mode == '1' else str(detail.get(f) or '').strip()[:50] for f in DETAIL_FIELDS}   # cash has no TrxID / card
    if new_mode == old_mode and amt == old_amt and charge == old_charge and new_detail == old_detail:
        raise RuleError('Nothing was changed.')

    diff = amt - old_amt
    if diff:
        due = invoice_due(inv.pk)
        new_due = due - diff
        if diff > 0 and new_due < -TOL:
            raise RuleError('The bill would be paid more than its total. Due on bill %s now: Tk %s, so the amount can go up by Tk %s at most.'
                            % (inv.inv_no or inv.pk, max(due, ZERO), max(due, ZERO)))
        if diff < 0 and new_due > TOL and not getattr(inv.org_id, 'is_due_payable', False):   # is_due_payable True = due bill allowed
            raise RuleError('Due is not allowed for this organization, so the amount can not be lowered (bill %s would have Tk %s due).'
                            % (inv.inv_no or inv.pk, new_due))

    given, change = float(pay.given_amt or 0), float(pay.change_amt or 0)
    if given > 0:   # cash tendered: keep it, the change follows the new amount
        given = max(given, float(amt))
        change = round(given - float(amt), 2)
    old_detail.update(given_amt=float(pay.given_amt or 0), change_amt=float(pay.change_amt or 0))

    cash_change = _cash_part(new_mode, amt, charge) - _cash_part(old_mode, old_amt, old_charge)

    acct = {}
    if new_mode != old_mode:   # the Banks Setup account picked for the old pay mode does not fit the new one
        acct = dict(bank_id=None, mb_account_id=None)
    payment_list.objects.filter(pk=pay.pk).update(pay_mode=new_mode, pay_amt=float(amt), cashout_charge=float(charge), given_amt=given,
                                                  change_amt=change, ss_modifier=user, ss_modified_on=timezone.now(), **new_detail, **acct)
    dd = drawer_day(pay.pay_date, sess)
    day = CD.branch_day(inv.branch_id_id, dd)
    closed = bool(day and day.status == DayBook.CLOSED)
    if cash_change and not closed:   # a closed day keeps the cash_on_hands its close set (= the count)
        from bank_statement.models import cash_on_hands
        row, _ = cash_on_hands.objects.get_or_create(org_id=inv.org_id, branch_id=inv.branch_id, cash_date=dd,
                                                     defaults={'on_hand_cash': 0})   # the row of the day whose drawer it is in
        cash_on_hands.objects.filter(pk=row.pk).update(on_hand_cash=F('on_hand_cash') + float(cash_change))
    if new_mode != old_mode or amt != old_amt or charge != old_charge:
        NonCashCheck.objects.filter(src=NonCashCheck.SRC_PAYMENT, src_id=pay.pk).delete()
    _refresh_session(sess)

    new_detail.update(given_amt=given, change_amt=change)
    if closed:
        new_detail['day_close'] = _refresh_day(day)
    return PaymentCorrection.objects.create(
        org_id=inv.org_id_id, branch_id=inv.branch_id_id, pay_id=pay.pk, inv_id=inv.pk, inv_no=inv.inv_no or '', pay_date=pay.pay_date,
        collection_mode=cm, old_pay_mode=old_mode, new_pay_mode=new_mode, old_pay_amt=old_amt, new_pay_amt=amt,
        old_cashout_charge=old_charge, new_cashout_charge=charge, old_detail=old_detail, new_detail=new_detail,
        cash_change=cash_change, reason=reason[:250], changed_by=user)


@transaction.atomic
def delete_payment(user, org_id, branch_id, pay_id, reason=''):
    """Delete a Collection / Due collection taken by mistake. Same locks as a change. The bill's due goes up by the amount
    (not allowed when due is not allowed for the organization). Cash on Hand / Day Close / counter follow, like a change.
    The deleted payment is kept in the change log (old values, new = Deleted)."""
    from item_pos.models import payment_list
    pay = (payment_list.objects.select_for_update(of=('self',)).select_related('inv_id', 'inv_id__org_id', 'inv_id__branch_id')
           .filter(pk=pay_id, inv_id__org_id=org_id).first())
    if not pay or not pay.inv_id:
        raise RuleError('Payment not found.')
    inv = pay.inv_id
    if branch_id and inv.branch_id_id != int(branch_id):
        raise RuleError('This payment is not of your branch.')
    cm = str(pay.collection_mode or '').strip()
    if cm not in CORRECTABLE:
        raise RuleError('Only a Collection or Due collection can be deleted here (not a refund or reward point adjustment).')
    if inv.is_cancel:
        raise RuleError('Bill %s is cancelled. Its payments can not be changed.' % (inv.inv_no or inv.pk))
    sess = _owners(org_id, inv.branch_id_id, pay.pay_date).get(str(pay.pk))
    msg = pay_lock(pay.pay_date, inv.branch_id_id, sess)
    if msg:
        raise RuleError(msg)
    reason = (reason or '').strip()
    if len(reason) < 5:
        raise RuleError('Write why the payment is deleted (at least 5 characters).')

    old_mode = str(pay.pay_mode or '').strip() or '1'
    old_amt, old_charge = money(pay.pay_amt), money(pay.cashout_charge)
    new_due = invoice_due(inv.pk) + old_amt
    if new_due > TOL and not getattr(inv.org_id, 'is_due_payable', False):
        raise RuleError('Due is not allowed for this organization, so this payment can not be deleted (bill %s would have Tk %s due). '
                        'Use Change to put the right pay mode instead.' % (inv.inv_no or inv.pk, new_due))

    old_detail = {f: getattr(pay, f) or '' for f in DETAIL_FIELDS}
    old_detail.update(given_amt=float(pay.given_amt or 0), change_amt=float(pay.change_amt or 0),
                      bank_id=pay.bank_id_id, mb_account_id=pay.mb_account_id_id, remarks=pay.remarks or '')
    cash_change = -_cash_part(old_mode, old_amt, old_charge)
    pay_pk, pay_date = pay.pk, pay.pay_date

    NonCashCheck.objects.filter(src=NonCashCheck.SRC_PAYMENT, src_id=pay_pk).delete()
    payment_list.objects.filter(pk=pay_pk).delete()

    dd = drawer_day(pay_date, sess)
    day = CD.branch_day(inv.branch_id_id, dd)
    closed = bool(day and day.status == DayBook.CLOSED)
    if cash_change and not closed:
        from bank_statement.models import cash_on_hands
        row, _ = cash_on_hands.objects.get_or_create(org_id=inv.org_id, branch_id=inv.branch_id, cash_date=dd, defaults={'on_hand_cash': 0})
        cash_on_hands.objects.filter(pk=row.pk).update(on_hand_cash=F('on_hand_cash') + float(cash_change))
    _refresh_session(sess)

    new_detail = {'deleted': True}
    if closed:
        new_detail['day_close'] = _refresh_day(day)
    return PaymentCorrection.objects.create(
        org_id=inv.org_id_id, branch_id=inv.branch_id_id, pay_id=pay_pk, inv_id=inv.pk, inv_no=inv.inv_no or '', pay_date=pay_date,
        collection_mode=cm, old_pay_mode=old_mode, new_pay_mode=DELETED, old_pay_amt=old_amt, new_pay_amt=ZERO,
        old_cashout_charge=old_charge, new_cashout_charge=ZERO, old_detail=old_detail, new_detail=new_detail,
        cash_change=cash_change, reason=reason[:250], changed_by=user)


# ------------------------------------------------------------------ page
def day_rows(org_id, branch_id, d):
    from item_pos.models import payment_list
    qs = (payment_list.objects.filter(inv_id__org_id=org_id, inv_id__branch_id=branch_id, pay_date=d, collection_mode__in=CORRECTABLE)
          .order_by('-ss_created_on', '-pay_id'))
    rows = list(qs.values('pay_id', 'pay_date', 'pay_mode', 'collection_mode', 'pay_amt', 'cashout_charge', 'given_amt', 'change_amt',
                          'card_info', 'pay_mob_number', 'pay_reference', 'bank_name', 'inv_id', 'inv_id__inv_no', 'inv_id__customer_name',
                          'inv_id__is_cancel', 'ss_creator__username', 'ss_created_on'))
    if not rows:
        return rows
    owners = _owners(org_id, branch_id, d)
    first = first_day(branch_id)
    times = {}
    for pid in PaymentCorrection.objects.filter(pay_id__in=[r['pay_id'] for r in rows]).values_list('pay_id', flat=True):
        times[pid] = times.get(pid, 0) + 1
    for r in rows:
        r['mode'] = str(r['pay_mode'] or '').strip() or '1'
        r['mode_name'] = mode_name(r['mode'])
        r['cm_name'] = CM_NAME.get(str(r['collection_mode']).strip(), '')
        r['amount'] = money(r['pay_amt'])
        r['charge'] = money(r['cashout_charge'])
        r['ref'] = ' '.join(x for x in (r['pay_mob_number'], r['pay_reference'], r['card_info'], r['bank_name']) if x)
        r['times'] = times.get(r['pay_id'], 0)
        r['lock'] = ('Bill is cancelled.' if r['inv_id__is_cancel'] else pay_lock(r['pay_date'], branch_id, owners.get(str(r['pay_id'])), first))
    return rows


@login_required()
def page(request):
    from .views import has_page, _scope
    if not has_page(request.user, PAGE_LINK):
        return render(request, 'finance_accounts/no_access.html', {'page_name': PAGE_TITLE}, status=403)
    from .views import _parse
    sc = _scope(request, need_branch=True)
    src = request.POST if request.method == 'POST' else request.GET
    log_date = src.get('log_date') or ''
    pd = _parse(src.get('pay_date'), CD.today())
    if request.method == 'POST' and request.POST.get('action') == 'delete':
        try:
            c = delete_payment(request.user, sc['org_id'], sc['branch_id'], request.POST.get('pay_id'), request.POST.get('reason', ''))
            messages.success(request, 'Payment of bill %s deleted: %s Tk %s.' % (c.inv_no or c.inv_id, mode_name(c.old_pay_mode), c.old_pay_amt))
        except RuleError as e:
            messages.error(request, str(e))
        return redirect(reverse('payment_correction') + '?org=%s&branch=%s&pay_date=%s' % (sc['org_id'], sc['branch_id'] or '', pd))
    if request.method == 'POST':
        try:
            c = correct(request.user, sc['org_id'], sc['branch_id'], request.POST.get('pay_id'), request.POST.get('pay_mode'),
                        request.POST.get('pay_amt'), request.POST.get('cashout_charge') or '0',
                        {f: request.POST.get(f, '') for f in DETAIL_FIELDS}, request.POST.get('reason', ''))
            messages.success(request, 'Payment of bill %s changed: %s Tk %s  ->  %s Tk %s.' % (
                c.inv_no or c.inv_id, mode_name(c.old_pay_mode), c.old_pay_amt, mode_name(c.new_pay_mode), c.new_pay_amt))
        except RuleError as e:
            messages.error(request, str(e))
        return redirect(reverse('payment_correction') + '?org=%s&branch=%s&pay_date=%s' % (sc['org_id'], sc['branch_id'] or '', pd))

    d = CD.today()
    ld = _parse(log_date, d)
    rows = day_rows(sc['org_id'], sc['branch_id'], pd) if sc['branch_id'] else []
    logs = list(PaymentCorrection.objects.filter(org_id=sc['org_id'], branch_id=sc['branch_id'] or 0, changed_on__date=ld).select_related('changed_by'))
    for g in logs:
        g.old_mode_name, g.new_mode_name = mode_name(g.old_pay_mode), mode_name(g.new_pay_mode)
        g.who = CD.uname(g.changed_by)
    ctx = dict(sc=sc, page_title=PAGE_TITLE, page_about=PAGE_ABOUT, page_icon='bx-transfer-alt', active='paycorrect',
               rows=rows, logs=logs, log_date=ld, today=d, pay_date=pd, modes=MODES, mfs=MFS, day_msg=day_note(sc['branch_id'], pd) if sc['branch_id'] else None,
               open_n=sum(1 for r in rows if not r['lock']))
    return render(request, 'finance_accounts/payment_correction.html', ctx)
