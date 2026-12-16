import sys
import json
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField, IntegerField, Case, When, Value, CharField
from django.db import transaction
from datetime import date, datetime
from collections import defaultdict
from django.utils import timezone
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from dateutil.relativedelta import relativedelta
from po_receive.models import po_receive_details
from purchase_order.models import purchase_order_list, purchase_orderdtls
from item_setup.models import items
from po_return.models import po_return_details
from po_return_receive.models import po_return_received_details
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from G_R_N_with_without.models import without_GRN, without_GRNdtl
from registrations.models import in_registrations
from bank_statement.models import cash_on_hands
from . models import opening_balance, paymentsdtls
from supplier_setup.models import suppliers
from organizations.models import branchslist, organizationlst
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def openingBalanceManagerAPI(request):
    user = request.user

    if user.is_superuser:
        # If the user is a superuser, retrieve all organizations
        org_list = organizationlst.objects.filter(is_active=True).all()
    elif user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []
    
    context = {
        'org_list': org_list,
    }

    return render(request, 'clients_transection/add_opening_balance.html', context)


# get registration list
@login_required()
def getRegistrationsListAPI(request):
    search_query = request.GET.get('search_query', '')
    org_id_wise_filter = request.GET.get('org_filter', '')

    # Initialize an empty Q object for dynamic filters
    filter_kwargs = Q()

    # Add search conditions only if search_query is not empty
    if search_query:
        filter_kwargs |= Q(full_name__icontains=search_query) | Q(customer_no__icontains=search_query) | Q(mobile_number__icontains=search_query)

    # Add org_id filter condition only if org_id_wise_filter is not empty
    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)

    # Apply filter_kwargs to the query
    reg_data = in_registrations.objects.filter(is_active=True).filter(filter_kwargs)

    data = []
    for reg in reg_data:
        data.append({
            'reg_id': reg.reg_id,
            'customer_no': reg.customer_no,
            'full_name': reg.full_name,
            'mobile_number': reg.mobile_number,
        })

    return JsonResponse({'data': data})


# registration value click to show
@login_required()
def selectRegistrationListAPI(request, reg_id):

    try:
        reg_list = get_object_or_404(in_registrations, reg_id=reg_id)

        regis_Dtls = []

        regis_Dtls.append({
            'reg_id': reg_list.reg_id,
            'customer_no': reg_list.customer_no,
            'mobile_number': reg_list.mobile_number,
            'full_name': reg_list.full_name,
            'address': reg_list.address,
            'gender': reg_list.gender,
            'marital_status': reg_list.marital_status,
            'blood_group': reg_list.blood_group,
            'dateofbirth': reg_list.dateofbirth,
        })

        context = {
            'regis_Dtls': regis_Dtls,
        }

        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})
    

# opening balance transaction add view
@login_required()
def saveOpBalanceTransactionAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id=data.get('filter_org')
    reg_id=data.get('reg_id')
    is_debited=data.get('is_debited', False)
    is_credited=data.get('is_credited', False)
    op_amount = data.get('op_amount')
    descriptions = data.get('descriptions')

    try:
        org_instance = organizationlst.objects.get(org_id=org_id)
    except organizationlst.DoesNotExist:
        resp['errmsg'] = 'Organization not found'
        return JsonResponse(resp)

    try:
        reg_instance = in_registrations.objects.get(reg_id=reg_id)
    except in_registrations.DoesNotExist:
        resp['errmsg'] = 'Registration not found'
        return JsonResponse(resp)

    opb_trans = opening_balance(
        org_id=org_instance,
        reg_id=reg_instance,
        opb_amount=op_amount,
        is_debited=is_debited,
        is_credited=is_credited,
        descriptions=descriptions,
        ss_creator = request.user,
        ss_modifier = request.user,
    )
    opb_trans.save()

    resp = {'success': True, 'msg': 'Saved successfully'}

    return JsonResponse(resp)


@login_required()
def getOpeningBalancesAmountAPI(request):
    if request.method == "GET":
        # Get the organization and registration IDs from the query parameters
        org_id = request.GET.get('org_id')
        reg_id = request.GET.get('reg_id')

        # Filter the opening balances based on org_id and reg_id
        opening_balances = opening_balance.objects.all()

        if org_id:
            opening_balances = opening_balances.filter(org_id=org_id)

        if reg_id:
            opening_balances = opening_balances.filter(reg_id=reg_id)

        # Retrieve the values to return
        opening_balances = opening_balances.values(
            'opb_id',
            'opb_date',
            'org_id',
            'reg_id',
            'is_debited',
            'is_credited',
            'descriptions',
            'opb_amount',
        )
        
        data = list(opening_balances)  # Convert queryset to a list of dictionaries
        return JsonResponse(data, safe=False)
    

@login_required()
def deleteopeningBalancesDetailsModalAPI(request):
    opb_data = {}
    if request.method == 'GET':
        data = request.GET
        opb_id = ''
        if 'opb_id' in data:
            opb_id = data['opb_id']
        if opb_id.isnumeric() and int(opb_id) > 0:
            opb_data = opening_balance.objects.filter(opb_id=opb_id).first()

    context = {
        'opb_data': opb_data,
    }
    return render(request, 'clients_transection/delete_confirmation.html', context)
    

@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def openingBalancesDetailsDeleteAPI(request, opb_id):
    if request.method == 'DELETE':
        try:
            # Get all the matching chalan details
            opening_DtlIDs = opening_balance.objects.filter(opb_id=opb_id)
            if opening_DtlIDs.exists():
                # Delete the current opening_DtlIDs entry
                opening_DtlIDs.delete()
                return JsonResponse({'success': True, 'msg': 'Successfully deleted'})
            else:
                return JsonResponse({'success': False, 'errmsg': f'Opening Balance details with ID {opb_id} not found.'})
        except Exception as e:
            return JsonResponse({'success': False, 'errmsg': f'Error occurred: {str(e)}'})
    

# ===================================== Reg clients payments =====================================

@login_required()
def regClientsPaymentManagerAPI(request):
    user = request.user

    if user.is_superuser:
        # If the user is a superuser, retrieve all organizations
        org_list = organizationlst.objects.filter(is_active=True).all()
    elif user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    # Ensure branch_list is always initialized
    branch_list = []

    if user.branch_id is not None:
        # If the user has an associated branch, retrieve only that branch
        branch_list = branchslist.objects.filter(is_active=True, branch_id=user.branch_id)
    
    context = {
        'org_list': org_list,
        'branch_list': branch_list,
    }

    return render(request, 'reg_client_payment/reg_clients_payment.html', context)

# save payment data
PAY_MODE_NAMES = {1: 'Cash', 2: 'Check', 3: 'Debit Card', 4: 'Credit Card', 5: 'Bkash', 6: 'Nagad', 7: 'Upay', 8: 'UCash', 9: 'Bank Deposit'}


def _cash_on_hand(org_id, branch_id):
    # the same "cash in the drawer now" figure the Day Close book and the bank deposit check use:
    # today's open day -> opening + cash in - cash out of the day; no open day -> the cash_on_hands balance
    try:
        from finance_accounts.cashdesk import cash_available
        return round(float(cash_available(getattr(org_id, 'pk', org_id), getattr(branch_id, 'pk', branch_id))), 2)
    except Exception as e:
        print('cash_available error:', e)
        return round(cash_on_hands.objects.balance(org_id, branch_id), 2)


@login_required()
def getRegClientCashOnHandAPI(request):
    """Cash on hand of the org + branch, shown beside the Cash pay mode."""
    org_id = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')
    if not (org_id and str(org_id).isdigit() and branch_id and str(branch_id).isdigit()):
        return JsonResponse({'success': False, 'on_hand_cash': 0})
    return JsonResponse({'success': True, 'on_hand_cash': _cash_on_hand(int(org_id), int(branch_id))})


def _payment_lines(data, pay_amount):
    """Pay mode lines of one payment. New form sends pm_mode[] / pm_amount[] ...;
    an old form sends one pay_mode for the whole amount. Returns (lines, error)."""
    modes = data.getlist('pm_mode[]')
    if not modes:
        return [{
            'mode': int(data.get('pay_mode', 0) or 0), 'amt': round(pay_amount, 2),
            'card_info': data.get('card_info'), 'pay_mob_number': data.get('pay_mob_number'),
            'pay_reference': data.get('pay_reference'), 'bank_name': data.get('bank_name'),
            'pay_account': data.get('pay_account'),
        }], None
    amts = data.getlist('pm_amount[]')
    cards = data.getlist('pm_card_info[]')
    mobs = data.getlist('pm_mob_number[]')
    refs = data.getlist('pm_reference[]')
    banks = data.getlist('pm_bank_name[]')
    accs = data.getlist('pm_account[]')
    if len(accs) != len(modes):
        accs = [''] * len(modes)
    if not (len(modes) == len(amts) == len(cards) == len(mobs) == len(refs) == len(banks)):
        return None, 'Pay mode rows do not match. Please reload the page.'
    lines = []
    for i, m in enumerate(modes):
        try:
            mode = int(m)
            amt = round(float(amts[i] or 0), 2)
        except (TypeError, ValueError):
            return None, 'Invalid pay mode amount.'
        if mode not in PAY_MODE_NAMES:
            return None, 'Invalid pay mode.'
        if amt <= 0:
            continue
        cash = mode == 1
        lines.append({
            'mode': mode, 'amt': amt,
            'card_info': None if cash else (cards[i] or None),
            'pay_mob_number': None if cash else (mobs[i] or None),
            'pay_reference': None if cash else (refs[i] or None),
            'bank_name': None if cash else (banks[i] or None),
            'pay_account': None if cash else (accs[i] or None),
        })
    if not lines:
        return None, 'Enter the amount of at least one pay mode.'
    total = round(sum(l['amt'] for l in lines), 2)
    if abs(total - round(pay_amount, 2)) > 0.009:
        return None, 'Pay mode amounts (%s) must add up to the Pay Amount (%s).' % (total, round(pay_amount, 2))
    return lines, None


@login_required()
def saveregClientsPaymentTransactionAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id=data.get('filter_org')
    branch_id=data.get('branch_id')
    reg_id=data.get('reg_id')
    pay_amount = float(data.get('pay_amount', 0.0))
    descriptions = data.get('descriptions')
    pay_mode = int(data.get('pay_mode', 0))
    pay_type = data.get('pay_type')
    comments = data.get('comments')
    card_info = data.get('card_info')
    pay_mob_number = data.get('pay_mob_number')
    pay_reference = data.get('pay_reference')
    bank_name = data.get('bank_name')

    try:
        org_instance = organizationlst.objects.get(org_id=org_id)
    except organizationlst.DoesNotExist:
        resp['errmsg'] = 'Organization not found'
        return JsonResponse(resp)
    
    try:
        branch_instance = branchslist.objects.get(branch_id=branch_id)
    except branchslist.DoesNotExist:
        resp['errmsg'] = 'Branch not found'
        return JsonResponse(resp)

    try:
        reg_instance = in_registrations.objects.get(reg_id=reg_id)
    except in_registrations.DoesNotExist:
        resp['errmsg'] = 'Registration not found'
        return JsonResponse(resp)

    # ---- Local Purchase (LP) invoice wise payment: one row per ticked LP ----
    lp_ids = data.getlist('lp_pay_id[]')
    lp_amts = data.getlist('lp_pay_amt[]')
    lp_lines = []
    if lp_ids:
        if len(lp_ids) != len(lp_amts):
            resp['errmsg'] = 'LP payment list is not complete. Please reload the page.'
            return JsonResponse(resp)
        dues = {d['lp_id']: d for d in reg_client_lp_dues(org_id, reg_id)}
        for lp_id, amt in zip(lp_ids, lp_amts):
            try:
                lp_id = int(lp_id)
                amt = round(float(amt or 0), 2)
            except (TypeError, ValueError):
                resp['errmsg'] = 'Invalid LP payment amount'
                return JsonResponse(resp)
            if amt <= 0:
                continue
            d = dues.get(lp_id)
            if not d:
                resp['errmsg'] = 'This LP has no due now. Please reload the page.'
                return JsonResponse(resp)
            if amt > round(d['due'], 2) + 0.01:
                resp['errmsg'] = f"LP {d['lp_no']}: pay amount {amt:.2f} is more than its due {d['due']:.2f}"
                return JsonResponse(resp)
            lp_lines.append((d, amt))
        if not lp_lines:
            resp['errmsg'] = 'Enter the pay amount for the ticked LP(s)'
            return JsonResponse(resp)
        lp_total = round(sum(a for _, a in lp_lines), 2)
        if abs(lp_total - round(pay_amount, 2)) > 0.01:
            resp['errmsg'] = f'Pay Amount ({pay_amount:.2f}) must be the total of the ticked LPs ({lp_total:.2f})'
            return JsonResponse(resp)
        pay_amount = lp_total

    if pay_amount <= 0:
        resp['errmsg'] = 'Pay amount must be more than 0'
        return JsonResponse(resp)

    # one payment can be split over several pay modes (e.g. part Cash, part Bkash)
    modes, err = _payment_lines(data, pay_amount)
    if err:
        resp['errmsg'] = err
        return JsonResponse(resp)
    # Bank / Mobile Banking account each pay mode is paid from (org / branch of the logged-in user)
    from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
    acc_org, acc_branch = user_org_branch(request.user, org_instance.org_id, branch_instance.branch_id)
    for l in modes:
        try:
            l['bank'], l['mb'], label = resolve_pay_account(acc_org, acc_branch, l['mode'], l.get('pay_account'), required=True)
        except ValueError as e:
            resp['errmsg'] = '%s: %s' % (PAY_MODE_NAMES.get(l['mode'], ''), e)
            return JsonResponse(resp)
        if label:
            l['bank_name'] = label
    cash_total = round(sum(l['amt'] for l in modes if l['mode'] == 1), 2)

    # rows to save: (LP due row or None, pay mode line, amount). With LPs ticked the pay modes are
    # spread over the LPs in order, so every row has one LP and one pay mode.
    rows = []
    if lp_lines:
        left = [[l, l['amt']] for l in modes]
        k = 0
        for d, need in lp_lines:
            need = round(need, 2)
            while need > 0.009 and k < len(left):
                take = round(min(need, left[k][1]), 2)
                if take > 0:
                    rows.append((d, left[k][0], take))
                need = round(need - take, 2)
                left[k][1] = round(left[k][1] - take, 2)
                if left[k][1] <= 0.009:
                    k += 1
    else:
        rows = [(None, l, l['amt']) for l in modes]

    def _new_payment(amount, desc, line, lp_ref=None):
        return paymentsdtls(
            org_id=org_instance,
            branch_id=branch_instance,
            reg_id=reg_instance,
            is_reg_client=True,
            is_supplier_party=False,
            pay_amount=amount,
            lp_ref=lp_ref,
            descriptions=(desc or '')[:255],
            pay_mode=line['mode'],
            pay_type=pay_type,
            comments=comments,
            card_info=line['card_info'],
            pay_mob_number=line['pay_mob_number'],
            pay_reference=line['pay_reference'],
            bank_name=line['bank_name'],
            bank_id=line.get('bank'),
            mb_account_id=line.get('mb'),
            ss_creator = request.user,
            ss_modifier = request.user,
        )

    with transaction.atomic():
        # Cash can not go above the cash on hand of the branch (row locked so two payments can not both pass)
        coh = None
        if cash_total > 0:
            coh, _ = cash_on_hands.objects.select_for_update().get_or_create(
                org_id=org_instance, branch_id=branch_instance, defaults={'on_hand_cash': 0})
            on_hand = _cash_on_hand(org_instance, branch_instance)   # sum of all days, today's row is locked above
            if cash_total > on_hand + 0.009:
                resp['errmsg'] = 'Cash payment %s Tk is more than the cash on hand %s Tk. Pay the rest by another pay mode.' % (cash_total, on_hand)
                return JsonResponse(resp)

        for d, line, amt in rows:
            if d is not None:
                tag = f"LP {d['lp_no']}" + (f" / Inv {d['invoice_no']}" if d.get('invoice_no') else '')
                _new_payment(amt, f"{tag}: {descriptions or ''}".strip().rstrip(':'), line, lp_ref=d['lp_id']).save()
            else:
                _new_payment(amt, descriptions, line).save()

        if coh is not None:
            coh.on_hand_cash = F('on_hand_cash') - cash_total
            coh.save()

    used = ', '.join('%s %s' % (PAY_MODE_NAMES.get(l['mode'], l['mode']), l['amt']) for l in modes)
    resp = {'success': True, 'msg': 'Saved successfully' + (' - ' + used if len(modes) > 1 else '')}

    return JsonResponse(resp)

# ---------------------------------------------------------------- Local Purchase (LP) invoice wise dues
def reg_client_lp_dues(org_id, reg_id):
    """Credit LPs of a reg. client that still have something to pay, oldest first.

    Same sums as the client ledger (get_clients_trans_summary_report):
      bill    = sum(unit_price * qty - discount %)
      returns = returned qty - cancelled return qty, at the LP rate
      payable = bill - returns
      paid    = payments saved against this LP (lp_ref)
    Older payments that were saved without an LP are set against the oldest LPs first ("adjusted"),
    so the LP list never asks to pay the same money twice.
    """
    from local_purchase.models import local_purchase

    if not org_id or not reg_id:
        return []
    try:
        org_id = int(org_id)
        reg_id = int(reg_id)
    except (TypeError, ValueError):
        return []

    lps = (local_purchase.objects
           .filter(id_org=org_id, reg_id=reg_id, is_approved=True, is_credit=True)
           .prefetch_related('local_purchasedtl_set', 'lp_id2lprdtl')
           .order_by('transaction_date', 'lp_id'))

    def _net(price, qty, dis):
        amt = (price or 0) * (qty or 0)
        return amt - amt * ((dis or 0) / 100)

    rows = []
    for lp in lps:
        dtls = list(lp.local_purchasedtl_set.all())
        bill = sum(_net(d.unit_price, d.lp_rec_qty, d.dis_percentage) for d in dtls)
        first_dtl = {}
        for d in dtls:
            first_dtl.setdefault(d.item_id_id, d)
        ret = 0.0
        for r in lp.lp_id2lprdtl.all():
            d = first_dtl.get(r.item_id_id)
            if not d:
                continue
            if r.is_returned and (r.lp_return_qty or 0) > 0:
                ret += _net(d.unit_price, r.lp_return_qty, d.dis_percentage)
            if r.is_canceled and (r.is_cancel_qty or 0) > 0:
                ret -= _net(d.unit_price, r.is_cancel_qty, d.dis_percentage)
        rows.append({
            'lp_id': lp.lp_id,
            'lp_no': lp.lp_no,
            'lp_date': lp.transaction_date.strftime('%Y-%m-%d') if lp.transaction_date else '',
            'invoice_no': lp.invoice_no or '',
            'branch': lp.branch_id.branch_name if lp.branch_id else '',
            'bill_amt': round(bill, 2),
            'return_amt': round(ret, 2),
            'payable': round(bill - ret, 2),
            'paid': 0.0,
            'adjusted': 0.0,
        })

    if not rows:
        return []

    pays = paymentsdtls.objects.filter(org_id=org_id, reg_id=reg_id, is_reg_client=True)
    by_lp = defaultdict(float)
    for p in pays.filter(lp_ref__isnull=False).values('lp_ref').annotate(t=Sum('pay_amount')):
        by_lp[p['lp_ref']] = p['t'] or 0
    general = pays.filter(lp_ref__isnull=True).aggregate(t=Sum('pay_amount'))['t'] or 0

    for r in rows:
        r['paid'] = round(by_lp.get(r['lp_id'], 0), 2)
    for r in rows:  # oldest first
        if general <= 0:
            break
        left = r['payable'] - r['paid']
        if left <= 0:
            continue
        use = min(left, general)
        r['adjusted'] = round(use, 2)
        general -= use

    out = []
    for r in rows:
        r['due'] = round(r['payable'] - r['paid'] - r['adjusted'], 2)
        if r['due'] > 0.009:
            out.append(r)
    return out


@login_required()
def getRegClientLpDuesAPI(request):
    org_id = request.GET.get('org_id')
    reg_id = request.GET.get('reg_id')
    lps = reg_client_lp_dues(org_id, reg_id)
    return JsonResponse({'lps': lps, 'total_due': round(sum(r['due'] for r in lps), 2)})


# get payment dtls
@login_required()
def getpaymentDtlsDataAPI(request):

    if request.method == "GET":
        # Get the organization and registration IDs from the query parameters
        org_id = request.GET.get('org_id')
        reg_id = request.GET.get('reg_id')
        start_date_filter = request.GET.get('start_date', '').strip()
        end_date_filter = request.GET.get('end_date', '').strip()

        # Filter the opening balances based on org_id and reg_id
        paymentDtls = paymentsdtls.objects.filter(is_reg_client=True).all()

        if org_id:
            paymentDtls = paymentDtls.filter(org_id=org_id)

        if reg_id:
            paymentDtls = paymentDtls.filter(reg_id=reg_id)

        # Apply date range filter if both start and end dates are provided
        if start_date_filter and end_date_filter:
            try:
                start_date = datetime.strptime(start_date_filter, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_filter, '%Y-%m-%d').date()
                paymentDtls = paymentDtls.filter(pay_date__range=[start_date, end_date])
            except ValueError:
                return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD'}, status=400)

        elif start_date_filter:
            try:
                start_date = datetime.strptime(start_date_filter, '%Y-%m-%d').date()
                paymentDtls = paymentDtls.filter(pay_date__gte=start_date)
            except ValueError:
                return JsonResponse({'error': 'Invalid start_date format. Use YYYY-MM-DD'}, status=400)

        elif end_date_filter:
            try:
                end_date = datetime.strptime(end_date_filter, '%Y-%m-%d').date()
                paymentDtls = paymentDtls.filter(pay_date__lte=end_date)
            except ValueError:
                return JsonResponse({'error': 'Invalid end_date format. Use YYYY-MM-DD'}, status=400)

        # Retrieve the values to return
        paymentDtls = paymentDtls.annotate(
            creator_name=F('ss_creator__username')
        ).values(
            'pay_id',
            'pay_date',
            'card_info',
            'pay_mob_number',
            'pay_reference',
            'bank_name',
            'comments',
            'descriptions',
            'creator_name',
            'pay_mode',
            'pay_amount'
        )

        data = list(paymentDtls)  # Convert queryset to a list of dictionaries
        return JsonResponse(data, safe=False)


@login_required()
def deletepaymentDetailsModalAPI(request):
    pay_data = {}
    if request.method == 'GET':
        data = request.GET
        pay_id = ''
        if 'pay_id' in data:
            pay_id = data['pay_id']
        if pay_id.isnumeric() and int(pay_id) > 0:
            pay_data = paymentsdtls.objects.filter(pay_id=pay_id).first()

    context = {
        'pay_data': pay_data,
    }
    return render(request, 'reg_client_payment/delete_confirmation.html', context)


@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def paymentDetailsDeleteAPI(request, pay_id):
    try:
        # Try to get data from JSON body first
        try:
            data = json.loads(request.body)
            org_id = data.get('org_id')
            branch_id = data.get('branch_id')
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'errmsg': 'Invalid JSON body.'}, status=400)

        if not org_id or not branch_id:
            return JsonResponse({'success': False, 'errmsg': 'Missing org_id or branch_id.'}, status=400)

        # Fetch the payment details entry
        payment_Dtl = paymentsdtls.objects.filter(pay_id=pay_id).first()

        if not payment_Dtl:
            return JsonResponse({'success': False, 'errmsg': f'Payments details with ID {pay_id} not found.'}, status=404)

        # Retrieve values before deletion
        pay_mode = payment_Dtl.pay_mode
        pay_amount = payment_Dtl.pay_amount
        pay_date = payment_Dtl.pay_date

        today = date.today()                            # 29-06-2026
        one_month_ago = today - relativedelta(months=1) # 29-05-2026

        # ✅ Check: pay_date must be between 1 month ago and today (inclusive)
        if one_month_ago <= pay_date <= today:
            # Handle cash payment case
            if pay_mode == "1" and pay_amount:  # "1" represents cash payments
                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=org_id,
                    branch_id=branch_id,
                    defaults={'on_hand_cash': 0}
                )

                # Reverse the cash: add back the amount
                cashOnHands.on_hand_cash = F('on_hand_cash') + pay_amount
                cashOnHands.save(update_fields=['on_hand_cash'])

            # Delete the payment record
            payment_Dtl.delete()

            return JsonResponse({'success': True, 'msg': 'Successfully deleted'})
        else:
            return JsonResponse({
                'success': False,
                'errmsg': f'Only last 1 month payment transactions can be deleted. '
                          f'pay_date ({pay_date}) is out of allowed range '
                          f'({one_month_ago} to {today}).'
            }, status=400)

    except Exception as e:
        return JsonResponse({'success': False, 'errmsg': f'Error occurred: {str(e)}'}, status=500)