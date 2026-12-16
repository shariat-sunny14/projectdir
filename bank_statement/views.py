import sys
import json
from datetime import date, datetime
from django.db.models import Q, F, Sum, Prefetch, ExpressionWrapper, fields, FloatField
from django.db import models
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from organizations.models import branchslist, organizationlst
from bank_setup.models import bank_lists
from . models import cash_on_hands, daily_bank_statement


def _is_cash_method(pay_methord):
    """Deposits paid from the drawer (same rule as the accounts: cash / bank transfer / net banking come out of the cash)."""
    from finance_accounts.posting import DEPOSIT_METHOD_KEY
    return DEPOSIT_METHOD_KEY.get((pay_methord or 'cash').strip().lower(), 'cash') == 'cash'


def _check_cash(org_id, branch_id, amount):
    """Error text when the branch does not have this much cash on hand, else None."""
    from finance_accounts.cashdesk import check_cash_out, RuleError
    try:
        check_cash_out(int(org_id), int(branch_id), amount)
    except RuleError as e:
        return str(e)
    return None
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def bankStatementManagerAPI(request):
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
    return render(request, 'bank_statement/bank_statements/bank_statement_list.html', context)

@login_required()
def getBankStatementListsAPI(request):
    # Retrieve filter parameters from the frontend
    org_id_wise_filter = request.GET.get('org_id')
    branch_id_wise_filter = request.GET.get('branch_id')
    start_date_wise_filter = request.GET.get('start_date')
    end_date_wise_filter = request.GET.get('end_date')

    filter_kwargs = Q()

    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)
    
    if branch_id_wise_filter:  # Exclude branch_id if it's not provided
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)
        
    # Add date range filter conditions if start_date and end_date are provided
    if start_date_wise_filter and end_date_wise_filter:
        start_date = datetime.strptime(start_date_wise_filter, '%Y-%m-%d')
        end_date = datetime.strptime(end_date_wise_filter, '%Y-%m-%d')
        filter_kwargs &= Q(deposit_date__range=(start_date, end_date))

    # Apply dynamic filters to daily_bank_statement queryset
    deposit_data = daily_bank_statement.objects.filter(filter_kwargs).filter(is_bank_statement=True)
    
    # Convert expense data to a list of dictionaries
    depositData = []
    day_cache = {}
    for deposit in deposit_data:
        depositData.append({
            'deposit_id': deposit.deposit_id,
            'lock_reason': _deposit_lock_reason(request.user, deposit, day_cache) or '',
            'bank_name': deposit.bank_id.bank_name if deposit.bank_id else None,
            'account_no': deposit.bank_id.account_no if deposit.bank_id.account_no else None,
            'types_deposit': deposit.types_deposit,
            'pay_methord': deposit.pay_methord,
            'deposit_reason': deposit.deposit_reason,
            'deposit_date': deposit.deposit_date,
            'deposits_amt': deposit.deposits_amt,
        })

    # Return the filtered data as JSON
    return JsonResponse({'deposit_val': depositData})

# add BankStatement modal
@login_required()
def addBankStatementModelManageAPI(request):
    user = request.user

    bank_data = bank_lists.objects.filter(is_active=True, org_id=user.org_id).all()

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
        'bank_data': bank_data,
    }
    try:
        from finance_accounts.cashdesk import cp_field_ctx
        context.update(cp_field_ctx(request, 'BANK'))
    except Exception:
        pass
    return render(request, 'bank_statement/bank_statements/add_bank_statement.html', context)


# Expense add/update view
@login_required()
def addBankStatementAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id = data.get('org_id')
    branch_id = data.get('branch_id')
    bank_id = data.get('banks_name')
    types_deposit = data.get('types_deposits')
    deposits_amt = data.get('deposits_amt')
    pay_methord = data.get('pay_methord')
    deposit_reason = data.get('deposit_reason')
    deposit_date = data.get('deposits_date')

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            bank_instance = bank_lists.objects.get(bank_id=bank_id)

            deposit_data = daily_bank_statement()
            deposits_amt = float(deposits_amt)
            if deposits_amt > 0 and _is_cash_method(pay_methord):
                err = _check_cash(org_id, branch_id, deposits_amt)
                if err:
                    resp['errmsg'] = err
                    return JsonResponse(resp)
            if deposits_amt > 0:
                # Update or set the fields based on request data
                deposit_data.deposits_amt = deposits_amt
                deposit_data.deposit_date = deposit_date
                deposit_data.deposit_reason = deposit_reason
                deposit_data.types_deposit = types_deposit
                deposit_data.pay_methord = pay_methord
                deposit_data.org_id = organization_instance
                deposit_data.branch_id = branch_instance
                deposit_data.bank_id = bank_instance
                deposit_data.is_bank_statement = True
                deposit_data.is_branch_deposit = False
                deposit_data.is_branch_deposit_receive = False
                deposit_data.ss_creator = request.user
                deposit_data.ss_modifier = request.user
                deposit_data.save()

                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=organization_instance,
                    branch_id=branch_instance,
                    defaults={
                        'on_hand_cash': 0,  # Set default to 0 if not exists
                    }
                )
                # Subtract the deposits_amt from on_hand_cash
                cashOnHands.on_hand_cash = F('on_hand_cash') - deposits_amt
                cashOnHands.save()
                # Refresh from the database to get the updated value
                cashOnHands.refresh_from_db()

            resp['success'] = True
            resp['msg'] = 'Saved successfully'
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)



# =============================================xxxxx deposit at main branch xxxxx=============================================

@login_required()
def depositInbranchStatementAPI(request):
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
    return render(request, 'bank_statement/deposit_at_main_branch/deposit_at_main_branch_list.html', context)


@login_required()
def getDepositInBranchListsAPI(request):
    # Retrieve filter parameters from the frontend
    org_id_wise_filter = request.GET.get('org_id')
    branch_id_wise_filter = request.GET.get('branch_id')
    start_date_wise_filter = request.GET.get('start_date')
    end_date_wise_filter = request.GET.get('end_date')

    filter_kwargs = Q()

    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)
    
    if branch_id_wise_filter:  # Exclude branch_id if it's not provided
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)
        
    # Add date range filter conditions if start_date and end_date are provided
    if start_date_wise_filter and end_date_wise_filter:
        start_date = datetime.strptime(start_date_wise_filter, '%Y-%m-%d')
        end_date = datetime.strptime(end_date_wise_filter, '%Y-%m-%d')
        filter_kwargs &= Q(deposit_date__range=(start_date, end_date))

    # Apply dynamic filters to daily_bank_statement queryset
    deposit_data = daily_bank_statement.objects.filter(filter_kwargs).filter(is_branch_deposit=True)
    
    # Convert expense data to a list of dictionaries
    depositData = []
    day_cache = {}
    for deposit in deposit_data:
        depositData.append({
            'deposit_id': deposit.deposit_id,
            'lock_reason': _deposit_lock_reason(request.user, deposit, day_cache) or '',
            'sub_branch': deposit.sub_branch_id.branch_name,
            'main_branch': deposit.main_branch_id.branch_name,
            'types_deposit': deposit.types_deposit,
            'pay_methord': deposit.pay_methord,
            'deposit_reason': deposit.deposit_reason,
            'deposit_date': deposit.deposit_date,
            'deposits_amt': deposit.deposits_amt,
        })

    # Return the filtered data as JSON
    return JsonResponse({'deposit_val': depositData})


# add deposit at main branch Statement modal
@login_required()
def addDepositAtMainBranchModelAPI(request):
    user = request.user

    if user.is_superuser:
        # Superuser gets access to all
        org_list = organizationlst.objects.filter(is_active=True)
        sub_branch_data = branchslist.objects.filter(is_active=True, is_sub_branch=True)
        main_branch_data = branchslist.objects.filter(is_active=True, is_main_branch=True)

    elif user.org_id is not None:
        # If the user is tied to a specific org
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id)
        sub_branch_data = branchslist.objects.filter(is_active=True, org_id=user.org_id, branch_id=user.branch_id, is_sub_branch=True)
        main_branch_data = branchslist.objects.filter(is_active=True, org_id=user.org_id, is_main_branch=True)
    else:
        org_list = []
        sub_branch_data = []
        main_branch_data = []
        
    context = {
        'org_list': org_list,
        'sub_branch_data': sub_branch_data,
        'main_branch_data': main_branch_data,
    }
    try:
        from finance_accounts.cashdesk import cp_field_ctx
        context.update(cp_field_ctx(request, 'BANK'))
    except Exception:
        pass
    return render(request, 'bank_statement/deposit_at_main_branch/add_deposit_at_main_branch_model.html', context)


# save deposit at main branch to sub branch
@login_required()
def saveDepositAtMainBranchStatementAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id = data.get('org_id')
    sub_branch_id = data.get('sub_branch')
    main_branch_id = data.get('main_branch')
    types_deposit = data.get('types_deposits')
    deposits_amt = data.get('deposits_amt')
    pay_methord = data.get('pay_methord')
    deposit_reason = data.get('deposit_reason')
    deposit_date = data.get('deposits_date')

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            sub_branch_instance = branchslist.objects.get(branch_id=sub_branch_id)
            main_branch_instance = branchslist.objects.get(branch_id=main_branch_id)
            if str(sub_branch_id) == str(main_branch_id):
                resp['errmsg'] = 'The sub branch and the main branch can not be the same.'
                return JsonResponse(resp)

            deposit_data = daily_bank_statement()
            deposits_amt = float(deposits_amt)
            if deposits_amt > 0 and _is_cash_method(pay_methord):
                err = _check_cash(org_id, sub_branch_id, deposits_amt)
                if err:
                    resp['errmsg'] = err
                    return JsonResponse(resp)
            if deposits_amt > 0:
                # Update or set the fields based on request data
                deposit_data.deposits_amt = deposits_amt
                deposit_data.deposit_date = deposit_date
                deposit_data.deposit_reason = deposit_reason
                deposit_data.types_deposit = types_deposit
                deposit_data.pay_methord = pay_methord
                deposit_data.org_id = organization_instance
                deposit_data.branch_id = sub_branch_instance
                deposit_data.sub_branch_id = sub_branch_instance
                deposit_data.main_branch_id = main_branch_instance
                deposit_data.is_bank_statement = False
                deposit_data.is_branch_deposit = True
                deposit_data.is_branch_deposit_receive = False
                deposit_data.ss_creator = request.user
                deposit_data.ss_modifier = request.user
                deposit_data.save()

                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=organization_instance,
                    branch_id=sub_branch_instance,
                    defaults={
                        'on_hand_cash': 0,  # Set default to 0 if not exists
                    }
                )
                # Subtract the deposits_amt from on_hand_cash
                cashOnHands.on_hand_cash = F('on_hand_cash') - deposits_amt
                cashOnHands.save()
                # Refresh from the database to get the updated value
                cashOnHands.refresh_from_db()

            resp['success'] = True
            resp['msg'] = 'Saved successfully'
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)


# =============================================xxxxx deposit received at sub branch xxxxx=============================================

@login_required()
def depositReceivedInbranchStatementAPI(request):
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
    return render(request, 'bank_statement/deposit_rec_at_sub_branch/deposit_rec_at_sub_branch_list.html', context)


@login_required()
def getDepRecAtSubBranchListAPI(request):
    # Retrieve filter parameters from the frontend
    org_id_wise_filter = request.GET.get('org_id')
    branch_id_wise_filter = request.GET.get('branch_id')
    start_date_wise_filter = request.GET.get('start_date')
    end_date_wise_filter = request.GET.get('end_date')

    filter_kwargs = Q()

    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)
    
    if branch_id_wise_filter:  # Exclude branch_id if it's not provided
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)
        
    # Add date range filter conditions if start_date and end_date are provided
    if start_date_wise_filter and end_date_wise_filter:
        start_date = datetime.strptime(start_date_wise_filter, '%Y-%m-%d')
        end_date = datetime.strptime(end_date_wise_filter, '%Y-%m-%d')
        filter_kwargs &= Q(deposit_date__range=(start_date, end_date))

    # Apply dynamic filters to daily_bank_statement queryset
    deposit_data = list(daily_bank_statement.objects.filter(filter_kwargs).filter(is_branch_deposit_receive=True)
                        .select_related('sub_branch_id', 'main_branch_id'))
    sent_map = _sent_amounts(deposit_data)
    
    # Convert expense data to a list of dictionaries
    depositData = []
    day_cache = {}
    for deposit in deposit_data:
        sent = sent_map.get(deposit.deposit_id)
        depositData.append({
            'deposit_id': deposit.deposit_id,
            'lock_reason': _deposit_lock_reason(request.user, deposit, day_cache) or '',
            'sent_amt': sent,
            'diff_amt': round(float(deposit.deposits_amt or 0) - sent, 2) if sent is not None else None,
            'sub_branch': deposit.sub_branch_id.branch_name if deposit.sub_branch_id else '',
            'main_branch': deposit.main_branch_id.branch_name if deposit.main_branch_id else '',
            'types_deposit': deposit.types_deposit,
            'pay_methord': deposit.pay_methord,
            'deposit_reason': deposit.deposit_reason,
            'deposit_date': deposit.deposit_date,
            'deposits_amt': deposit.deposits_amt,
        })

    # Return the filtered data as JSON
    return JsonResponse({'deposit_val': depositData})


# add deposit received at sub main branch Statement modal
@login_required()
def addDepReceivedAtSubBranchModelAPI(request):
    user = request.user

    if user.is_superuser:
        # If the user is a superuser, retrieve all organizations
        org_list = organizationlst.objects.filter(is_active=True)
        sub_branch_data = branchslist.objects.filter(is_active=True, is_sub_branch=True)
        main_branch_data = branchslist.objects.filter(is_active=True, is_main_branch=True)
    elif user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id)
        sub_branch_data = branchslist.objects.filter(is_active=True, is_sub_branch=True)
        main_branch_data = branchslist.objects.filter(is_active=True, org_id=user.org_id, branch_id=user.branch_id, is_main_branch=True)
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []
        sub_branch_data = []
        main_branch_data = []

    context = {
        'org_list': org_list,
        'sub_branch_data': sub_branch_data,
        'main_branch_data': main_branch_data,
    }
    try:
        from finance_accounts.cashdesk import cp_field_ctx
        context.update(cp_field_ctx(request, 'BANK'))
    except Exception:
        pass
    return render(request, 'bank_statement/deposit_rec_at_sub_branch/add_dep_rec_at_sub_branch_model.html', context)


# save recieve deposit at sub branch to main branch
@login_required()
def saveReceivedDepositAtmainBranchAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id = data.get('org_id')
    sub_branch_id = data.get('sub_branch')
    main_branch_id = data.get('main_branch')
    types_deposit = data.get('types_deposits')
    deposits_amt = data.get('deposits_amt')
    pay_methord = data.get('pay_methord')
    deposit_reason = data.get('deposit_reason')
    deposit_date = data.get('deposits_date')

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            sub_branch_instance = branchslist.objects.get(branch_id=sub_branch_id)
            main_branch_instance = branchslist.objects.get(branch_id=main_branch_id)

            deposit_data = daily_bank_statement()
            deposits_amt = float(deposits_amt)

            if deposits_amt > 0:
                # Update or set the fields based on request data
                deposit_data.deposits_amt = deposits_amt
                deposit_data.deposit_date = deposit_date
                deposit_data.deposit_reason = deposit_reason
                deposit_data.types_deposit = types_deposit
                deposit_data.pay_methord = pay_methord
                deposit_data.org_id = organization_instance
                deposit_data.branch_id = main_branch_instance
                deposit_data.sub_branch_id = sub_branch_instance
                deposit_data.main_branch_id = main_branch_instance
                deposit_data.is_bank_statement = False
                deposit_data.is_branch_deposit = False
                deposit_data.is_branch_deposit_receive = True
                deposit_data.ss_creator = request.user
                deposit_data.ss_modifier = request.user
                deposit_data.save()

                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=organization_instance,
                    branch_id=main_branch_instance,
                    defaults={
                        'on_hand_cash': 0,  # Set default to 0 if not exists
                    }
                )
                # Subtract the deposits_amt from on_hand_cash
                cashOnHands.on_hand_cash = F('on_hand_cash') + deposits_amt
                cashOnHands.save()
                # Refresh from the database to get the updated value
                cashOnHands.refresh_from_db()

            resp['success'] = True
            resp['msg'] = 'Saved successfully'
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)

@login_required()
def cashOnHandsDateWiseAPI(request):
    """
    Date-wise cash on hands.
    GET/POST: org_id, branch_id, start_from (YYYY-MM-DD), end_from (YYYY-MM-DD, optional = start_from)

    Returns
      days            : every date row of the range  [{date, on_hand_cash}]
      total           : SUM of on_hand_cash in the range (net cash in - out of those dates)
      opening_balance : cash on hand before start_from (SUM of every earlier row)
      closing_balance : cash on hand at the end of end_from (opening_balance + total)
    """
    data = request.POST if request.method == 'POST' else request.GET
    org_id = data.get('org_id') or getattr(request.user, 'org_id', None)
    if not request.user.is_superuser and getattr(request.user, 'org_id', None):
        org_id = request.user.org_id   # a normal user only sees their own organization
    branch_id = data.get('branch_id') or getattr(request.user, 'branch_id', None)
    start_from = data.get('start_from') or data.get('date_from')
    end_from = data.get('end_from') or data.get('date_to') or start_from
    if not (org_id and branch_id and start_from):
        return JsonResponse({'status': 'error', 'message': 'org_id, branch_id and start_from are required'}, status=400)
    try:
        d1 = datetime.strptime(start_from[:10], '%Y-%m-%d').date()
        d2 = datetime.strptime(end_from[:10], '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'status': 'error', 'message': 'Dates must be YYYY-MM-DD'}, status=400)
    if d1 > d2:
        d1, d2 = d2, d1

    rows = cash_on_hands.objects.in_range(org_id, branch_id, d1, d2).order_by('cash_date')
    days = [{'date': r.cash_date.strftime('%Y-%m-%d'), 'on_hand_cash': round(float(r.on_hand_cash or 0), 2)} for r in rows]
    total = round(sum(x['on_hand_cash'] for x in days), 2)
    opening = round(cash_on_hands.objects.balance(org_id, branch_id, before=d1), 2)

    return JsonResponse({
        'status': 'success',
        'org_id': org_id,
        'branch_id': branch_id,
        'start_from': d1.strftime('%Y-%m-%d'),
        'end_from': d2.strftime('%Y-%m-%d'),
        'days': days,
        'total': total,
        'opening_balance': opening,
        'closing_balance': round(opening + total, 2),
    })


# ============================== deposits from sub branches waiting to be received at the main branch ==============================
@login_required()
def pendingBranchDepositsAPI(request):
    """Deposit at Main Branch rows (also the ones Day Close saved) that the main branch has not received yet."""
    org_id = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')
    qs = daily_bank_statement.objects.filter(is_branch_deposit=True, received_ref__isnull=True)
    if org_id:
        qs = qs.filter(org_id=org_id)
    if branch_id:
        qs = qs.filter(main_branch_id=branch_id)
    rows = [{
        'deposit_id': d.deposit_id,
        'deposit_date': d.deposit_date.strftime('%Y-%m-%d') if d.deposit_date else '',
        'sub_branch': d.sub_branch_id.branch_name if d.sub_branch_id else '',
        'main_branch': d.main_branch_id.branch_name if d.main_branch_id else '',
        'pay_methord': d.pay_methord or '',
        'deposit_reason': d.deposit_reason or '',
        'deposits_amt': round(float(d.deposits_amt or 0), 2),
    } for d in qs.select_related('sub_branch_id', 'main_branch_id').order_by('deposit_date', 'deposit_id')]
    return JsonResponse({'pending': rows, 'total': round(sum(r['deposits_amt'] for r in rows), 2)})


@login_required()
def receiveBranchDepositAPI(request):
    """Main branch receives one sub branch deposit: a "Deposit Received" row is saved for the same amount (today) and the
    sub branch row is marked as received, so it leaves the waiting list."""
    resp = {'success': False, 'errmsg': 'Failed'}
    if request.method != 'POST':
        resp['errmsg'] = 'Invalid request'
        return JsonResponse(resp)
    dep_id = request.POST.get('deposit_id')
    note = (request.POST.get('receive_note') or '').strip()
    try:
        with transaction.atomic():
            src = daily_bank_statement.objects.select_for_update().filter(deposit_id=dep_id, is_branch_deposit=True).first()
            if not src:
                resp['errmsg'] = 'Deposit not found'
                return JsonResponse(resp)
            if src.received_ref:
                resp['errmsg'] = 'This deposit is already received'
                return JsonResponse(resp)
            if str(request.POST.get('branch_id') or '') and str(request.POST.get('branch_id')) != str(src.main_branch_id_id):
                resp['errmsg'] = 'This deposit was sent to another branch'
                return JsonResponse(resp)
            from django.utils import timezone
            sent = float(src.deposits_amt or 0)
            # main branch gune je amount pelo seta (na dile pathano amount-i)
            raw = (request.POST.get('received_amt') or '').strip()
            try:
                amt = round(float(raw), 2) if raw else sent
            except ValueError:
                resp['errmsg'] = 'Enter a valid received amount.'
                return JsonResponse(resp)
            if amt <= 0:
                resp['errmsg'] = 'Received amount must be more than 0.'
                return JsonResponse(resp)
            diff = round(amt - sent, 2)
            extra_txt = ''
            if diff:
                extra_txt = ' | Sent Tk %s, received Tk %s (%s Tk %s)' % (sent, amt, 'excess' if diff > 0 else 'short', abs(diff))
            if note:
                extra_txt += ' | ' + note
            rec = daily_bank_statement(
                deposits_amt=amt, deposit_date=timezone.localdate(), pay_methord=src.pay_methord or 'Cash',
                types_deposit='Deposit Received', org_id=src.org_id, branch_id=src.main_branch_id,
                sub_branch_id=src.sub_branch_id, main_branch_id=src.main_branch_id,
                deposit_reason=('Received deposit #%s from %s (%s)%s' % (src.deposit_id, src.sub_branch_id.branch_name if src.sub_branch_id else '',
                                                                         src.deposit_date or '', extra_txt))[:250],
                is_bank_statement=False, is_branch_deposit=False, is_branch_deposit_receive=True,
                received_ref=src.deposit_id, ss_creator=request.user, ss_modifier=request.user)
            rec.save()
            src.received_ref = rec.deposit_id
            src.save(update_fields=['received_ref'])
            cash_row, _ = cash_on_hands.objects.get_or_create(org_id=src.org_id, branch_id=src.main_branch_id, defaults={'on_hand_cash': 0})
            cash_on_hands.objects.filter(pk=cash_row.pk).update(on_hand_cash=F('on_hand_cash') + amt)
            resp['success'] = True
            resp['msg'] = 'Received Tk %s from %s' % (amt, src.sub_branch_id.branch_name if src.sub_branch_id else 'sub branch')
            if diff:
                resp['msg'] += ' (%s Tk %s)' % ('excess' if diff > 0 else 'short', abs(diff))
    except Exception as e:
        resp['errmsg'] = str(e)
    return JsonResponse(resp)


# =============================================xxxxx edit / delete (Bank Statement + Deposit at Main Branch) xxxxx=============================================
# Accounts journal (finance_accounts.posting.src_bank) daily_bank_statement theke live hisab hoy (deposit_date diye), tai
# row update / delete korlei ledger thik thake. Save er somoy cash_on_hands er AJKER (save er din) row theke amount kata
# hoyechilo, tai edit / delete e oi save er diner row tei difference ferot / kata hoy.
#   * Day Close hoye gele (deposit date ba save er din) change kora jabe na.
#   * Deposit at Main Branch: main branch receive kore fellle change kora jabe na.
BANK_TYPES = ['Current Deposit Account', 'Savings Bank Account', 'Fixed Deposit Account']
PAY_METHODS = ['Cash', 'Credit card', 'Debit card', 'Cheques', 'Mobile Payments', 'Bank transfer', 'Digital wallet', 'Net Banking']


def _dep_kind(dep):
    if dep.is_bank_statement:
        return 'bank'
    if dep.is_branch_deposit:
        return 'branch'
    return 'receive' if dep.is_branch_deposit_receive else 'other'


def _dep_cash_sign(dep):
    """+1 when the row brought cash IN (Deposit Received), -1 when it took cash out (bank / main branch deposit)."""
    return 1 if dep.is_branch_deposit_receive else -1


def _sent_amounts(rows):
    """{receive deposit_id: amount the sub branch sent} for received rows linked to a sub branch deposit."""
    refs = {r.received_ref: r.deposit_id for r in rows if r.is_branch_deposit_receive and r.received_ref}
    if not refs:
        return {}
    src = daily_bank_statement.objects.filter(deposit_id__in=list(refs), is_branch_deposit=True).values_list('deposit_id', 'deposits_amt')
    return {refs[i]: float(a or 0) for i, a in src}


def _dep_saved_date(dep):
    from django.utils import timezone
    if dep.ss_created_on:
        ts = dep.ss_created_on
        return timezone.localtime(ts).date() if timezone.is_aware(ts) else ts.date()
    return dep.deposit_date


def _day_closed(branch_id, d, day_cache=None):
    if not branch_id or not d:
        return False
    key = (branch_id, d)
    if day_cache is not None and key in day_cache:
        return day_cache[key]
    closed = False
    try:
        from finance_accounts.cashdesk import branch_day
        from finance_accounts.models import DayBook
        day = branch_day(branch_id, d)
        closed = bool(day and day.status == DayBook.CLOSED)
    except Exception:
        pass
    if day_cache is not None:
        day_cache[key] = closed
    return closed


def _deposit_lock_reason(user, dep, day_cache=None):
    """None when the deposit row may be edited / deleted, else the reason it is locked."""
    if not user.is_superuser and getattr(user, 'org_id', None) and dep.org_id_id and str(dep.org_id_id) != str(user.org_id):
        return 'You have no access to this entry.'
    kind = _dep_kind(dep)
    if kind == 'other':
        return 'This entry can not be changed here.'
    if kind == 'branch' and dep.received_ref:
        return 'The main branch has already received this deposit (#%s). It can not be changed.' % dep.received_ref
    for d in {dep.deposit_date, _dep_saved_date(dep)}:
        if _day_closed(dep.branch_id_id, d, day_cache):
            return 'Day Close of %s is done for this branch. Reopen that day in Accounts > Day Close first.' % d.strftime('%d %b %Y')
    return None


def _dep_cash_adjust(dep, delta):
    """Add delta to the cash_on_hands row of the day the deposit was saved."""
    if not delta or not dep.org_id_id or not dep.branch_id_id:
        return
    row, _ = cash_on_hands.objects.get_or_create(
        org_id=dep.org_id, branch_id=dep.branch_id, cash_date=_dep_saved_date(dep), defaults={'on_hand_cash': 0})
    cash_on_hands.objects.filter(pk=row.pk).update(on_hand_cash=F('on_hand_cash') + delta)


@login_required()
def editDepositModalAPI(request, deposit_id):
    dep = daily_bank_statement.objects.select_related('org_id', 'branch_id', 'bank_id', 'sub_branch_id', 'main_branch_id').filter(deposit_id=deposit_id).first()
    reason = 'Entry not found.' if not dep else _deposit_lock_reason(request.user, dep)
    context = {'dep': dep, 'lock_reason': reason}
    if dep and not reason:
        context.update({
            'kind': _dep_kind(dep),
            'sent_amt': _sent_amounts([dep]).get(dep.deposit_id),
            'edit_amt': '%.2f' % float(dep.deposits_amt or 0),
            'bank_data': bank_lists.objects.filter(is_active=True, org_id=dep.org_id_id) if dep.is_bank_statement else [],
            'bank_types': BANK_TYPES,
            'pay_methods': PAY_METHODS if (dep.pay_methord or 'Cash') in PAY_METHODS else PAY_METHODS + [dep.pay_methord],
        })
    return render(request, 'bank_statement/deposit_edit_modal.html', context)


@login_required()
def updateDepositAPI(request, deposit_id):
    resp = {'success': False, 'errmsg': 'Failed'}
    if request.method != 'POST':
        resp['errmsg'] = 'Invalid request.'
        return JsonResponse(resp)
    data = request.POST
    try:
        new_amt = float(data.get('deposits_amt') or 0)
    except (TypeError, ValueError):
        new_amt = -1
    if new_amt <= 0:
        resp['errmsg'] = 'Enter a valid deposit amount.'
        return JsonResponse(resp)
    try:
        new_date = datetime.strptime((data.get('deposits_date') or '').strip()[:10], '%Y-%m-%d').date()
    except ValueError:
        resp['errmsg'] = 'Deposit date must be YYYY-MM-DD.'
        return JsonResponse(resp)

    try:
        with transaction.atomic():
            dep = daily_bank_statement.objects.select_for_update().filter(deposit_id=deposit_id).first()
            if not dep:
                resp['errmsg'] = 'Entry not found.'
                return JsonResponse(resp)
            lock = _deposit_lock_reason(request.user, dep)
            if lock:
                resp['errmsg'] = lock
                return JsonResponse(resp)
            if new_date != dep.deposit_date and _day_closed(dep.branch_id_id, new_date):
                resp['errmsg'] = 'Day Close of %s is done for this branch. Pick another date.' % new_date.strftime('%d %b %Y')
                return JsonResponse(resp)

            pay = (data.get('pay_methord') or dep.pay_methord or 'Cash').strip()
            old_amt = float(dep.deposits_amt or 0)
            extra = new_amt - old_amt
            if dep.is_branch_deposit_receive:
                extra = old_amt - new_amt     # received kom korle drawer theke cash ber hoy
            if extra > 0 and (dep.is_branch_deposit_receive or _is_cash_method(pay)):
                err = _check_cash(dep.org_id_id, dep.branch_id_id, extra)
                if err:
                    resp['errmsg'] = err
                    return JsonResponse(resp)

            if dep.is_bank_statement:
                bank_id = data.get('banks_name')
                if bank_id:
                    dep.bank_id = bank_lists.objects.get(bank_id=bank_id)
                if data.get('types_deposits'):
                    dep.types_deposit = data.get('types_deposits')[:50]
            dep.pay_methord = pay[:50]
            dep.deposits_amt = new_amt
            dep.deposit_date = new_date
            dep.deposit_reason = (data.get('deposit_reason') or '').strip()[:250]
            dep.ss_modifier = request.user
            dep.save()

            # cash: purono amount ferot, notun amount boshano (save er diner row e)
            _dep_cash_adjust(dep, (new_amt - old_amt) * _dep_cash_sign(dep))

            resp['success'] = True
            resp['msg'] = 'Updated successfully'
    except Exception as e:
        resp['errmsg'] = str(e)
    return JsonResponse(resp)


@login_required()
def deleteDepositAPI(request, deposit_id):
    resp = {'success': False, 'errmsg': 'Failed'}
    if request.method != 'POST':
        resp['errmsg'] = 'Invalid request.'
        return JsonResponse(resp)
    try:
        with transaction.atomic():
            dep = daily_bank_statement.objects.select_for_update().filter(deposit_id=deposit_id).first()
            if not dep:
                resp['errmsg'] = 'Entry not found.'
                return JsonResponse(resp)
            lock = _deposit_lock_reason(request.user, dep)
            if lock:
                resp['errmsg'] = lock
                return JsonResponse(resp)
            _dep_cash_adjust(dep, -float(dep.deposits_amt or 0) * _dep_cash_sign(dep))
            if dep.is_branch_deposit_receive and dep.received_ref:
                # sub branch er deposit abar "Waiting to be received" list e fire jabe
                daily_bank_statement.objects.filter(deposit_id=dep.received_ref, received_ref=dep.deposit_id).update(received_ref=None)
            dep.delete()
            resp['success'] = True
            resp['msg'] = 'Deleted successfully'
    except Exception as e:
        resp['errmsg'] = str(e)
    return JsonResponse(resp)
