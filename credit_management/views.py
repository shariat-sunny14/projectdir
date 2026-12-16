import sys
import json
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField, IntegerField, Case, When, Value, CharField
from django.db.models.functions import Coalesce
from django.db import transaction
from datetime import datetime, timedelta
from collections import defaultdict
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from po_receive.models import po_receive_details
from purchase_order.models import purchase_order_list, purchase_orderdtls
from item_setup.models import items
from po_return.models import po_return_details
from po_return_receive.models import po_return_received_details
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from G_R_N_with_without.models import without_GRN, without_GRNdtl
from clients_transection.models import paymentsdtls
from bank_statement.models import cash_on_hands
from without_G_R_N_return.models import grn_return_details
from . models import credit_transactions
from supplier_setup.models import suppliers
from organizations.models import branchslist, organizationlst
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def supplierOpeningBalanceAPI(request):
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

    return render(request, 'supplier_opening_balance/supplier_opening_balance.html', context)
    # return render(request, 'supplier_opening_balance/supplier_opening_balance_copy.html', context)


@login_required()
def supplierLedgerReportListsAPI(request):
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

    return render(request, 'supplier_ledger_report/supplier_ledger_report.html', context)

@login_required()
def supplierClientsDetailsReportsAPI(request, supplier_id=None):
    user = request.user
    
    if user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    supp_data = suppliers.objects.filter(is_active=True, supplier_id=supplier_id).first()

    context = {
        'org_data': org_list,
        'supp_data': supp_data,
    }

    return render(request, 'supplier_ledger_report/supplier_ledger_details_report.html', context)


@login_required()
def getSuppLedgerReportListsAPI(request):
    org_id = request.GET.get('filter_org', '')

    # Filtering
    filter_kwargs = Q()
    if org_id:
        filter_kwargs &= Q(org_id=org_id)

    # Query only necessary fields
    suppliers_list = suppliers.objects.filter(filter_kwargs).values(
        'supplier_id', 'supplier_no', 'supplier_name', 'phone', 'company_name', 'is_active', 'org_id__org_name'
    )

    # Rename `org_id__org_name` to `org_name`
    data = [
        {**item, 'org_name': item.pop('org_id__org_name', None)}
        for item in suppliers_list
    ]

    return JsonResponse({'data': data})


# get client list
@login_required()
def getClientsListAPI(request):
    supp_search_query = request.GET.get('supp_search_query', '')
    org_id_wise_filter = request.GET.get('org_filter', '')

    # Initialize an empty Q object for dynamic filters
    filter_kwargs = Q()

    # Add search conditions only if supp_search_query is not empty
    if supp_search_query:
        filter_kwargs |= Q(supplier_name__icontains=supp_search_query) | Q(supplier_no__icontains=supp_search_query)

    # Add org_id filter condition only if org_id_wise_filter is not empty
    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)

    # Include the static flags in the filter
    static_filters = (Q(supplier_flag=2) | Q(b2bclient_flag=4))

    # Combine static filters with dynamic filters
    combined_filters = static_filters & filter_kwargs

    # Apply combined_filters to the query
    supp_data = suppliers.objects.filter(is_active=True).filter(combined_filters)

    data = []
    for supp_item in supp_data:
        data.append({
            'supplier_id': supp_item.supplier_id,
            'supplier_no': supp_item.supplier_no,
            'supplier_name': supp_item.supplier_name,
            'phone_no': supp_item.phone,
        })

    return JsonResponse({'data': data})


# credit transaction add view
@login_required()
def addCreditTransactionAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id=data.get('filter_org')
    branch_id=data.get('filter_branch')
    supplier_id=data.get('supplier_id')
    is_debited=data.get('is_debited', False)
    is_credited=data.get('is_credited', False)
    credit_payment=data.get('credit_payment')
    descriptions=data.get('descriptions', '')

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
        supplier_instance = suppliers.objects.get(supplier_id=supplier_id)
    except suppliers.DoesNotExist:
        resp['errmsg'] = 'Supplier not found'
        return JsonResponse(resp)

    credit_trans = credit_transactions(
        org_id=org_instance,
        branch_id=branch_instance,
        supplier_id=supplier_instance,
        credit_payment=credit_payment,
        is_debited=is_debited,
        is_credited=is_credited,
        descriptions=descriptions,
        ss_creator = request.user,
        ss_modifier = request.user,
    )
    credit_trans.save()
    resp = {'success': True, 'msg': 'Saved successfully'}

    return JsonResponse(resp)


@login_required()
def getSupplierOpBalAmtAPI(request):
    if request.method == "GET":
        # Get the organization and registration IDs from the query parameters
        org_id = request.GET.get('org_id')
        branch_id = request.GET.get('branch_id')
        supplier_id = request.GET.get('supplier_id')

        # Filter the opening balances based on org_id and reg_id
        supp_op_bal = credit_transactions.objects.all()

        if org_id:
            supp_op_bal = supp_op_bal.filter(org_id=org_id)

        if branch_id:
            supp_op_bal = supp_op_bal.filter(branch_id=branch_id)

        if supplier_id:
            supp_op_bal = supp_op_bal.filter(supplier_id=supplier_id)

        # Retrieve the values to return
        supp_op_bal = supp_op_bal.values(
            'credit_id',
            'credit_pay_date',
            'org_id',
            'branch_id',
            'supplier_id',
            'is_debited',
            'is_credited',
            'descriptions',
            'credit_payment',
        )
        
        data = list(supp_op_bal)  # Convert queryset to a list of dictionaries
        return JsonResponse(data, safe=False)

@login_required()
def deleteSupplierOpBalDtlsModalAPI(request):
    opb_data = {}
    if request.method == 'GET':
        data = request.GET
        credit_id = ''
        if 'credit_id' in data:
            credit_id = data['credit_id']
        if credit_id.isnumeric() and int(credit_id) > 0:
            opb_data = credit_transactions.objects.filter(credit_id=credit_id).first()

    context = {
        'opb_data': opb_data,
    }
    return render(request, 'supplier_opening_balance/delete_confirmation.html', context)
    

@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def supplierOpBalDtlsDeleteAPI(request, credit_id):
    if request.method == 'DELETE':
        try:
            # Get all the matching chalan details
            opening_DtlIDs = credit_transactions.objects.filter(credit_id=credit_id)
            if opening_DtlIDs.exists():
                # Delete the current opening_DtlIDs entry
                opening_DtlIDs.delete()
                return JsonResponse({'success': True, 'msg': 'Successfully deleted'})
            else:
                return JsonResponse({'success': False, 'errmsg': f'Opening Balance details with ID {credit_id} not found.'})
        except Exception as e:
            return JsonResponse({'success': False, 'errmsg': f'Error occurred: {str(e)}'})

# ================================ report ================================

# get transaction summary report
@login_required()
def getTransactionsSummaryReportAPI(request):
    try:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            supplier_id = request.GET.get('supplier_id')
            org_id = request.GET.get('org_id')

            if not supplier_id or not supplier_id.isdigit():
                return JsonResponse({'error': 'Invalid supplier_id'}, status=400)
        
            if not org_id or not org_id.isdigit():
                return JsonResponse({'error': 'Invalid org_id'}, status=400)

            data = []
            supplier_id = int(supplier_id)
            org_id = int(org_id)

            # Fetch credited transactions
            credited_trans = credit_transactions.objects.filter(is_credited=True, org_id=org_id, supplier_id=supplier_id)
            for trans in credited_trans:
                data.append({
                    'credit_id': trans.credit_id,
                    'debit_opening': '0',
                    'credit_opening': trans.credit_payment,
                    'debit_payment': '0',
                    'credit_payment': '0',
                    'credit_pay_date': trans.credit_pay_date,
                    'type_of': 'Opening Balance (Cr.)'
                })

            # Fetch debited transactions
            debited_trans = credit_transactions.objects.filter(is_debited=True, org_id=org_id, supplier_id=supplier_id)
            for trans in debited_trans:
                data.append({
                    'credit_id': trans.credit_id,
                    'debit_opening': trans.credit_payment,
                    'credit_opening': '0',
                    'debit_payment': '0',
                    'credit_payment': '0',
                    'credit_pay_date': trans.credit_pay_date,
                    'type_of': 'Opening Balance (Dr.)'
                })

            # Fetch supplier payment details
            supp_paydtls = paymentsdtls.objects.filter(is_supplier_party=True, org_id=org_id, supplier_id=supplier_id)
            for paydtls in supp_paydtls:
                data.append({
                    'credit_id': paydtls.pay_id,
                    'debit_opening': '0',
                    'credit_opening': '0',
                    'debit_payment': paydtls.pay_amount,
                    'credit_payment': '0',
                    'credit_pay_date': paydtls.pay_date,
                    'type_of': 'Supplier Payment Details (Dr.)'
                })

            # Fetch without GRN transactions
            wo_grn_trans = without_GRNdtl.objects.filter(
                wo_grn_id__supplier_id=supplier_id,
                wo_grn_id__id_org=org_id,
                wo_grn_id__is_approved=True,
            )

            wo_grn_trans = wo_grn_trans.values('wo_grn_id').annotate(
                wo_grn_total_qty=Sum('wo_grn_qty'),
                wo_grn_total_payment=Sum(
                    ExpressionWrapper(
                        F('wo_grn_qty') * F('unit_price') * (1 - Coalesce(F('dis_percentage'), 0.0) / 100.0),
                        output_field=FloatField()
                    )
                )
            )

            for wo_grn_recd in wo_grn_trans:
                wo_grn_instance = without_GRN.objects.get(wo_grn_id=wo_grn_recd['wo_grn_id'])
                wo_grn_date = wo_grn_instance.transaction_date
                wo_grn_payment = float(wo_grn_recd['wo_grn_total_payment'] or 0)
                carring_lifting_cost = float(wo_grn_instance.carrying_lifting_cost or 0)

                # Fetch item-wise details for this wo_grn_id
                item_details = list(wo_grn_trans.filter(wo_grn_id=wo_grn_instance).values(
                    'item_id__item_name', 'wo_grn_qty', 'unit_price', 'dis_percentage', 'item_id__item_uom_id__item_uom_name'
                ))

                # Rename "item_id__item_name" to "item_name"
                for item in item_details:
                    item["item_name"] = item.pop("item_id__item_name")
                    item["item_uom"] = item.pop("item_id__item_uom_id__item_uom_name")

                data.append({
                    'credit_id': wo_grn_instance.wo_grn_no,
                    'item_details': item_details,  # Include item-wise details
                    'debit_opening': '0',
                    'credit_opening': '0',
                    'debit_payment': '0', #if wo_grn_instance.is_credit else wo_grn_payment
                    'credit_payment': wo_grn_payment if wo_grn_instance.is_credit else wo_grn_payment,
                    'lifting_cost' : carring_lifting_cost if carring_lifting_cost else 0,
                    'debit_lifting_cost': '0', #if wo_grn_instance.is_credit else carring_lifting_cost
                    'credit_lifting_cost': carring_lifting_cost if wo_grn_instance.is_credit else carring_lifting_cost,
                    'credit_pay_date': wo_grn_date,
                    'type_of': 'Without GRN Received (Cr.)' if wo_grn_instance.is_credit else 'Without GRN Received Debited/Credited (Cash)'
                })
                
            ###########
            # grn return details (USE returned_date and show individual records)
            wo_grn_return_trans = grn_return_details.objects.filter(
                supplier_id=supplier_id,
                id_org=org_id,
                is_returned=True,
            )

            wo_grn_return_trans = wo_grn_return_trans.annotate(
                total_payment=ExpressionWrapper(
                    F('return_qty') * F('unit_price') * (1 - Coalesce(F('dis_percentage'), 0.0) / 100.0),
                    output_field=FloatField()
                )
            )

            grouped_returns = {}

            for return_obj in wo_grn_return_trans:

                wo_grn_instance = return_obj.wo_grn_id

                returned_date = datetime.strptime(
                    return_obj.returned_date, "%Y-%m-%d"
                ).date() if return_obj.returned_date else None

                store_name = wo_grn_instance.store_id.store_name if wo_grn_instance.store_id else None

                wo_grn_payment = float(return_obj.total_payment or 0)

                group_key = f"{wo_grn_instance.wo_grn_id}_{returned_date}"

                # -----------------------------
                # Create Parent Group
                # -----------------------------

                if group_key not in grouped_returns:

                    grouped_returns[group_key] = {
                        'credit_id': wo_grn_instance.wo_grn_no,
                        'invoice_no': wo_grn_instance.invoice_no,
                        'store_name': store_name,

                        # item_id wise dictionary (temporary)
                        'item_map': {},

                        'debit_opening': '0',
                        'credit_opening': '0',

                        'debit_payment': 0,
                        'credit_payment': '0',

                        'lifting_cost': 0,
                        'debit_lifting_cost': 0,
                        'credit_lifting_cost': 0,

                        'credit_pay_date': returned_date,
                        'type_of': 'Without GRN Return (Dr.)',
                        'descrip': return_obj.returned_remarks,
                    }

                # -----------------------------
                # ITEM LEVEL GROUPING
                # -----------------------------

                item_id = return_obj.item_id_id

                if item_id not in grouped_returns[group_key]['item_map']:

                    grouped_returns[group_key]['item_map'][item_id] = {
                        "item_name": return_obj.item_id.item_name if return_obj.item_id else None,
                        "item_uom": return_obj.item_id.item_uom_id.item_uom_name
                                    if return_obj.item_id and return_obj.item_id.item_uom_id else None,

                        "wo_grn_qty": 0,
                        "unit_price": return_obj.unit_price,
                        "dis_percentage": return_obj.dis_percentage,
                    }

                # SUM quantity
                grouped_returns[group_key]['item_map'][item_id]['wo_grn_qty'] += float(return_obj.return_qty or 0)

                # SUM payment
                grouped_returns[group_key]['debit_payment'] += wo_grn_payment


            # -----------------------------
            # Convert item_map → item_details list
            # -----------------------------

            for key in grouped_returns:
                grouped_returns[key]['item_details'] = list(grouped_returns[key]['item_map'].values())
                del grouped_returns[key]['item_map']


            # Push to main list
            data.extend(grouped_returns.values())
            

            return JsonResponse(data, safe=False)
        else:
            return JsonResponse({'error': 'Invalid request'}, status=400)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# get transaction details report
@login_required()
def getCreditTransactionsAPI(request):
    try:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            supplier_id = request.GET.get('supplier_id')
            org_id = request.GET.get('org_id')
            from_date = request.GET.get('from_date')
            to_date = request.GET.get('to_date')

            if not supplier_id or not supplier_id.isdigit():
                return JsonResponse({'error': 'Invalid supplier_id'}, status=400)
            if not org_id or not org_id.isdigit():
                return JsonResponse({'error': 'Invalid org_id'}, status=400)

            data = []
            supplier_id = int(supplier_id)
            org_id = int(org_id)

            # Convert date strings to actual date objects
            if from_date and to_date:
                try:
                    from_date = datetime.strptime(from_date, "%Y-%m-%d")
                    to_date = datetime.strptime(to_date, "%Y-%m-%d")
                except ValueError:
                    return JsonResponse({'error': 'Invalid date format'}, status=400)

            filters = {'supplier_id': supplier_id, 'org_id': org_id}
            filterspaydtls = {'supplier_id': supplier_id, 'org_id': org_id}
            filtersgrn = {'supplier_id': supplier_id, 'org_id': org_id}
            if from_date and to_date:
                filters['credit_pay_date__range'] = (from_date, to_date)
                filterspaydtls['pay_date__range'] = (from_date, to_date)
                filtersgrn['transaction_date__range'] = (from_date, to_date)

            # Fetch credited transactions
            credited_trans = credit_transactions.objects.filter(**filters, is_credited=True)
            for trans in credited_trans:
                data.append({
                    'credit_id': trans.credit_id,
                    'invoice_no': '',
                    'store_name': '',
                    'debit_opening': '0',
                    'credit_opening': trans.credit_payment,
                    'debit_payment': '0',
                    'credit_payment': '0',
                    'credit_pay_date': trans.credit_pay_date,
                    'type_of': 'Opening Balance (Cr.)',
                    'descrip': '',
                })

            # Fetch debited transactions
            debited_trans = credit_transactions.objects.filter(**filters, is_debited=True)
            for trans in debited_trans:
                data.append({
                    'credit_id': trans.credit_id,
                    'invoice_no': '',
                    'wo_grn_no': '',
                    'store_name': '',
                    'debit_opening': trans.credit_payment,
                    'credit_opening': '0',
                    'debit_payment': '0',
                    'credit_payment': '0',
                    'credit_pay_date': trans.credit_pay_date,
                    'type_of': 'Opening Balance (Dr.)',
                    'descrip': '',
                })

            # Fetch supplier payment details
            supp_paydtls = list(paymentsdtls.objects.filter(**filterspaydtls, is_supplier_party=True))
            # GRN / purchase invoice wise payments (grn_ref) and cash paid on a GRN (wo_grn_id): show that GRN's items too
            pay_grn_ids = {p.grn_ref or p.wo_grn_id_id for p in supp_paydtls if (p.grn_ref or p.wo_grn_id_id)}
            pay_grns = {g.wo_grn_id: g for g in without_GRN.objects.filter(wo_grn_id__in=pay_grn_ids)}
            pay_grn_items = defaultdict(list)
            for it in (without_GRNdtl.objects.filter(wo_grn_id__in=pay_grn_ids)
                       .values('wo_grn_id', 'item_id__item_name', 'wo_grn_qty', 'unit_price', 'dis_percentage', 'item_id__item_uom_id__item_uom_name')
                       .order_by('wo_grndtl_id')):
                pay_grn_items[it['wo_grn_id']].append({
                    'item_name': it['item_id__item_name'],
                    'item_uom': it['item_id__item_uom_id__item_uom_name'],
                    'wo_grn_qty': it['wo_grn_qty'],
                    'unit_price': it['unit_price'],
                    'dis_percentage': it['dis_percentage'],
                })
            for paydtls in supp_paydtls:
                pay_grn = pay_grns.get(paydtls.grn_ref or paydtls.wo_grn_id_id)
                data.append({
                    'credit_id': paydtls.pay_id,
                    'invoice_no': (pay_grn.invoice_no or '') if pay_grn else '',
                    'wo_grn_no': pay_grn.wo_grn_no if pay_grn else "",
                    'item_details': pay_grn_items.get(pay_grn.wo_grn_id, []) if pay_grn else [],
                    'store_name': '',
                    'debit_opening': '0',
                    'credit_opening': '0',
                    'debit_payment': paydtls.pay_amount,
                    'credit_payment': '0',
                    'credit_pay_date': paydtls.pay_date,
                    'type_of': 'Supplier Payment Details (Dr.)',
                    'descrip': paydtls.descriptions,
                })

            # Fetch without GRN transactions
            wo_grn_trans = without_GRNdtl.objects.filter(
                wo_grn_id__supplier_id=supplier_id,
                wo_grn_id__id_org=org_id,
                wo_grn_id__is_approved=True,
                wo_grn_id__transaction_date__range=filtersgrn.get('transaction_date__range', None),
            )

            wo_grn_trans = wo_grn_trans.values('wo_grn_id').annotate(
                wo_grn_total_qty=Sum('wo_grn_qty'),
                wo_grn_total_payment=Sum(
                    ExpressionWrapper(
                        F('wo_grn_qty') * F('unit_price') * (1 - Coalesce(F('dis_percentage'), 0.0) / 100.0),
                        output_field=FloatField()
                    )
                )
            )

            for wo_grn_recd in wo_grn_trans:
                wo_grn_instance = without_GRN.objects.get(wo_grn_id=wo_grn_recd['wo_grn_id'])
                wo_grn_date = wo_grn_instance.transaction_date
                store_name = wo_grn_instance.store_id.store_name if wo_grn_instance.store_id else None
                wo_grn_payment = float(wo_grn_recd['wo_grn_total_payment'] or 0)
                carring_lifting_cost = float(wo_grn_instance.carrying_lifting_cost or 0)

                # Fetch item-wise details for this wo_grn_id
                item_details = list(wo_grn_trans.filter(wo_grn_id=wo_grn_instance).values(
                    'item_id__item_name', 'wo_grn_qty', 'unit_price', 'dis_percentage', 'item_id__item_uom_id__item_uom_name'
                ))

                # Rename "item_id__item_name" to "item_name"
                for item in item_details:
                    item["item_name"] = item.pop("item_id__item_name")
                    item["item_uom"] = item.pop("item_id__item_uom_id__item_uom_name")

                data.append({
                    'credit_id': wo_grn_instance.wo_grn_no,
                    'invoice_no': wo_grn_instance.invoice_no,
                    'wo_grn_no': '',
                    'store_name': store_name,
                    'item_details': item_details,  # Include item-wise details
                    'debit_opening': '0',
                    'credit_opening': '0',
                    'debit_payment': '0', #if wo_grn_instance.is_credit else wo_grn_payment
                    'credit_payment': wo_grn_payment if wo_grn_instance.is_credit else wo_grn_payment,
                    'lifting_cost' : carring_lifting_cost if carring_lifting_cost else 0,
                    'debit_lifting_cost': '0', #if wo_grn_instance.is_credit else carring_lifting_cost
                    'credit_lifting_cost': carring_lifting_cost if wo_grn_instance.is_credit else carring_lifting_cost,
                    'credit_pay_date': wo_grn_date,
                    'type_of': 'Without GRN Received (Cr.)' if wo_grn_instance.is_credit else 'Without GRN Received Debited/Credited (Cash)',
                    'descrip': '',
                })
            
            # #######
            # grn return details (USE returned_date and show individual records)
            wo_grn_return_trans = grn_return_details.objects.filter(
                supplier_id=supplier_id,
                id_org=org_id,
                is_returned=True,
            )

            if from_date and to_date:
                wo_grn_return_trans = wo_grn_return_trans.filter(
                    returned_date__range=(from_date.strftime("%Y-%m-%d"), to_date.strftime("%Y-%m-%d"))
                )

            wo_grn_return_trans = wo_grn_return_trans.annotate(
                total_payment=ExpressionWrapper(
                    F('return_qty') * F('unit_price') * (1 - Coalesce(F('dis_percentage'), 0.0) / 100.0),
                    output_field=FloatField()
                )
            )

            grouped_returns = {}

            for return_obj in wo_grn_return_trans:

                wo_grn_instance = return_obj.wo_grn_id

                returned_date = datetime.strptime(
                    return_obj.returned_date, "%Y-%m-%d"
                ).date() if return_obj.returned_date else None

                store_name = wo_grn_instance.store_id.store_name if wo_grn_instance.store_id else None

                wo_grn_payment = float(return_obj.total_payment or 0)

                group_key = f"{wo_grn_instance.wo_grn_id}_{returned_date}"

                # -----------------------------
                # Create Parent Group
                # -----------------------------

                if group_key not in grouped_returns:

                    grouped_returns[group_key] = {
                        'credit_id': wo_grn_instance.wo_grn_no,
                        'invoice_no': wo_grn_instance.invoice_no,
                        'store_name': store_name,
                        'wo_grn_no': '',

                        # item_id wise dictionary (temporary)
                        'item_map': {},

                        'debit_opening': '0',
                        'credit_opening': '0',

                        'debit_payment': 0,
                        'credit_payment': '0',

                        'lifting_cost': 0,
                        'debit_lifting_cost': 0,
                        'credit_lifting_cost': 0,

                        'credit_pay_date': returned_date,
                        'type_of': 'Without GRN Return (Dr.)',
                        'descrip': return_obj.returned_remarks,
                    }

                # -----------------------------
                # ITEM LEVEL GROUPING
                # -----------------------------

                item_id = return_obj.item_id_id

                if item_id not in grouped_returns[group_key]['item_map']:

                    grouped_returns[group_key]['item_map'][item_id] = {
                        "item_name": return_obj.item_id.item_name if return_obj.item_id else None,
                        "item_uom": return_obj.item_id.item_uom_id.item_uom_name
                                    if return_obj.item_id and return_obj.item_id.item_uom_id else None,

                        "wo_grn_qty": 0,
                        "unit_price": return_obj.unit_price,
                        "dis_percentage": return_obj.dis_percentage,
                    }

                # SUM quantity
                grouped_returns[group_key]['item_map'][item_id]['wo_grn_qty'] += float(return_obj.return_qty or 0)

                # SUM payment
                grouped_returns[group_key]['debit_payment'] += wo_grn_payment


            # -----------------------------
            # Convert item_map → item_details list
            # -----------------------------

            for key in grouped_returns:
                grouped_returns[key]['item_details'] = list(grouped_returns[key]['item_map'].values())
                del grouped_returns[key]['item_map']


            # Push to main list
            data.extend(grouped_returns.values())

            data = sorted(data, key=lambda x: x['credit_pay_date'], reverse=False)    

            return JsonResponse(data, safe=False)
        else:
            return JsonResponse({'error': 'Invalid request'}, status=400)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# @login_required()
# def getCreditTransactionsAPI(request):
#     try:
#         if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
#             supplier_id = request.GET.get('supplier_id')
#             branch_id = request.GET.get('branch_id')

#             if supplier_id and supplier_id.isdigit():
#                 data = []
                
#                 # Filter credited transactions
#                 credited_trans = credit_transactions.objects.filter(supplier_id=int(supplier_id), is_credited=True)
#                 if branch_id and branch_id.isdigit():
#                     credited_trans = credited_trans.filter(branch_id_id=int(branch_id))
#                 for Ctrans in credited_trans:
#                     data.append({
#                         'credit_id': Ctrans.credit_id,
#                         'debit_payment': '0',
#                         'credit_payment': Ctrans.credit_payment,
#                         'credit_pay_date': Ctrans.credit_pay_date,
#                         'type_of': 'Cash Credited (Asset)'
#                     })

#                 # Filter debited transactions
#                 debited_trans = credit_transactions.objects.filter(supplier_id=int(supplier_id), is_debited=True)
#                 if branch_id and branch_id.isdigit():
#                     debited_trans = debited_trans.filter(branch_id_id=int(branch_id))
#                 for trans in debited_trans:
#                     data.append({
#                         'credit_id': trans.credit_id,
#                         'debit_payment': trans.credit_payment,
#                         'credit_payment': '0',
#                         'credit_pay_date': trans.credit_pay_date,
#                         'type_of': 'Cash Debited (Asset)'
#                     })

#                 ################# invoice wise sales collection, due collection and Refund transactions
#                 # invoice_list table
#                 invice_datas = invoice_list.objects.filter(supplier_id=int(supplier_id))

#                 if branch_id and branch_id.isdigit():
#                     invice_datas = invice_datas.filter(branch_id_id=int(branch_id))
                    
#                 for invoice in invice_datas:
#                     payment_details = payment_list.objects.filter(inv_id=invoice)
#                     sales_details = invoicedtl_list.objects.filter(inv_id=invoice)
#                     # other expense or rent or fare
#                     other_expense = rent_others_exps.objects.filter(inv_id=invoice, is_buyer=True)

#                     # sales details
#                     grand_sale_amt = 0
#                     grand_total_dis = 0
#                     grand_total_gross_dis = 0
#                     grand_vat_tax = 0
#                     grand_cancel_amt = 0
#                     tot_buyer_carryin_cost = 0 

#                     # other expense or rent or fare    
#                     for other_exp in other_expense:
#                         buyer_carryin_cost = other_exp.other_exps_amt
#                         tot_buyer_carryin_cost += buyer_carryin_cost

#                         # data.append({
#                         #     'credit_id': other_exp.other_exps_id,
#                         #     'debit_payment': other_exp.other_exps_amt,
#                         #     'credit_payment': '0',
#                         #     'credit_pay_date': other_exp.other_exps_date,
#                         #     'type_of': 'Other Expense or fare'
#                         # })

#                     for sales in sales_details:
#                         # Calculate sale amount
#                         sale_amt = sales.qty * sales.sales_rate
#                         grand_sale_amt += sale_amt

#                         # Calculate item wise discount
#                         item_w_dis = sales.item_w_dis
#                         grand_total_dis += item_w_dis

#                         # Calculate total gross discount
#                         total_gross_dis = sales.gross_dis
#                         grand_total_gross_dis += total_gross_dis

#                         # Calculate total VAT tax
#                         item_wise_total_vat_tax = sales.gross_vat_tax
#                         grand_vat_tax += item_wise_total_vat_tax

#                         # Calculate total cancel amount
#                         total_item_cancel_amt = sales.sales_rate * sales.is_cancel_qty
#                         grand_cancel_amt += total_item_cancel_amt

#                         # Calculate total net bill for this invoice
#                         total_net_bill = ((grand_sale_amt + grand_vat_tax + tot_buyer_carryin_cost) - (grand_total_dis + grand_total_gross_dis))
#                         total_net_bill = round(total_net_bill, 2)

#                     data.append({
#                         'credit_id': invoice.inv_id,
#                         'debit_payment': total_net_bill,
#                         'credit_payment': '0',
#                         'credit_pay_date': invoice.invoice_date,
#                         'type_of': 'Sales (Asset)'
#                     })

#                     # if grand_cancel_amt > 0:
#                     #     data.append({
#                     #         'credit_id': invoice.inv_id,
#                     #         'debit_payment': grand_cancel_amt,
#                     #         'credit_payment': grand_cancel_amt,
#                     #         'credit_pay_date': invoice.invoice_date,
#                     #         'type_of': 'Sales (Asset) Cancel (debited/credited)'
#                     #     })

#                     for payment in payment_details:
#                         if payment.collection_mode == "1":
#                             data.append({
#                                     'credit_id': payment.inv_id.inv_id,
#                                     'debit_payment': '0',
#                                     'credit_payment': payment.pay_amt,
#                                     'credit_pay_date': payment.pay_date,
#                                     'type_of': 'Sales Collection'
#                                 })

#                         elif payment.collection_mode == "2":
#                             data.append({
#                                     'credit_id': payment.inv_id.inv_id,
#                                     'debit_payment': '0',
#                                     'credit_payment': payment.pay_amt,
#                                     'credit_pay_date': payment.pay_date,
#                                     'type_of': 'Sales Due Collection'
#                                 })
#                         elif payment.collection_mode == "3":
#                             data.append({
#                                     'credit_id': payment.inv_id.inv_id,
#                                     'debit_payment': payment.pay_amt,
#                                     'credit_payment': '0',
#                                     'credit_pay_date': payment.pay_date,
#                                     'type_of': 'Sales Collection Refunded'
#                                 })
#                         # elif payment.collection_mode == "4":
#                         #     data.append({
#                         #             'credit_id': payment.inv_id.inv_id,
#                         #             'debit_payment': '0',
#                         #             'credit_payment': payment.pay_amt,
#                         #             'credit_pay_date': payment.pay_date,
#                         #             'type_of': 'Credit Payment Adjusted'
#                         #         })
                        

#                 # Fetch without GRN transactions
#                 wo_grn_trans = without_GRNdtl.objects.filter(
#                     item_id__in=items.objects.all(),
#                     wo_grn_id__supplier_id=int(supplier_id),
#                     wo_grn_id__is_approved=True
#                 )

#                 if branch_id and branch_id.isdigit():
#                     wo_grn_trans = wo_grn_trans.filter(wo_grn_id__branch_id_id=int(branch_id))

#                 # Group by wo_grn_id, and calculate total quantity and total unit price
#                 wo_grn_trans = wo_grn_trans.values('wo_grn_id').annotate(
#                     wo_grn_total_qty=Sum('wo_grn_qty'),
#                     wo_grn_total_payment=Sum(F('wo_grn_qty') * F('unit_price'))
#                 )

#                 # Separate transactions based on is_credit and is_cash flags
#                 for wo_grn_recd in wo_grn_trans:
#                     wo_grn_instance = without_GRN.objects.get(wo_grn_id=wo_grn_recd['wo_grn_id'])
#                     wo_grn_date = wo_grn_instance.transaction_date
#                     wo_grn_credit_payment = float(wo_grn_recd['wo_grn_total_payment'])

#                     if wo_grn_instance.is_credit:
#                         data.append({
#                             'credit_id': wo_grn_instance.wo_grn_no,
#                             'debit_payment': '0',
#                             'credit_payment': wo_grn_credit_payment,
#                             'credit_pay_date': wo_grn_date,
#                             'type_of': 'Without GRN Received (Credited)'
#                         })
#                     else:
#                         data.append({
#                             'credit_id': wo_grn_instance.wo_grn_no,
#                             'debit_payment': wo_grn_credit_payment,
#                             'credit_payment': '0',
#                             'credit_pay_date': wo_grn_date,
#                             'type_of': 'Without GRN Received Debited (Cash)'
#                         })
#                         data.append({
#                             'credit_id': wo_grn_instance.wo_grn_no,
#                             'debit_payment': '0',
#                             'credit_payment': wo_grn_credit_payment,
#                             'credit_pay_date': wo_grn_date,
#                             'type_of': 'Without GRN Received Credited (Cash)'
#                         })

#                 # Fetch purchase order received transactions
#                 purchase_trans = po_receive_details.objects.filter(
#                     Q(po_id__is_credit=True) | Q(po_id__is_cash=True),  # Filter for both credit and cash transactions
#                     item_id__in=items.objects.all(),
#                     po_id__supplier_id_id=int(supplier_id)
#                 ).select_related('po_id', 'po_id__branch_id')

#                 if branch_id and branch_id.isdigit():
#                     purchase_trans = purchase_trans.filter(po_id__branch_id_id=int(branch_id))

#                 credit_payment_dict = {}
#                 credit_payment_dict_is_cash = {}

#                 for purch_recd in purchase_trans:
#                     order_detail = purchase_orderdtls.objects.filter(
#                         item_id=purch_recd.item_id,
#                         po_id=purch_recd.po_id_id
#                     ).first()

#                     if order_detail:
#                         unit_price = order_detail.unit_price
#                         credit_payment = purch_recd.receive_qty * unit_price
#                         received_date = purch_recd.received_date
#                         credit_id = purch_recd.po_id.po_no

#                         if purch_recd.po_id.is_cash:
#                             credit_payment_dict_is_cash.setdefault(credit_id, 0)
#                             credit_payment_dict_is_cash[credit_id] += credit_payment
#                         else:
#                             credit_payment_dict.setdefault(credit_id, 0)
#                             credit_payment_dict[credit_id] += credit_payment

#                 for credit_id, credit_payment in credit_payment_dict.items():
#                     data.append({
#                         'credit_id': credit_id,
#                         'debit_payment': '0',
#                         'credit_payment': credit_payment,
#                         'credit_pay_date': received_date,
#                         'type_of': 'Purchase Order Received (Credited)'
#                     })

#                 for credit_id, credit_payment_is_cash in credit_payment_dict_is_cash.items():
#                     data.append({
#                         'credit_id': credit_id,
#                         'debit_payment': credit_payment_is_cash,
#                         'credit_payment': '0',
#                         'credit_pay_date': received_date,
#                         'type_of': 'Purchase Order Received Debited (Cash)'
#                     })
#                     data.append({
#                         'credit_id': credit_id,
#                         'debit_payment': '0',
#                         'credit_payment': credit_payment_is_cash,
#                         'credit_pay_date': received_date,
#                         'type_of': 'Purchase Order Received Credited (Cash)'
#                     })

#                 # Fetch purchase order return transactions
#                 purchase_return_trans = po_return_details.objects.filter(
#                     Q(po_id__is_credit=True) | Q(po_id__is_cash=True),  # Filter for both credit and cash transactions
#                     item_id__in=items.objects.all(),
#                     po_id__supplier_id_id=int(supplier_id)
#                 ).select_related('po_id', 'po_id__branch_id')

#                 if branch_id and branch_id.isdigit():
#                     purchase_return_trans = purchase_return_trans.filter(po_id__branch_id_id=int(branch_id))

#                 return_credit_payment_dict = {}
#                 return_credit_payment_dict_is_cash = {}

#                 for purch_return in purchase_return_trans:
#                     return_detail = purchase_orderdtls.objects.filter(
#                         item_id=purch_return.item_id,
#                         po_id=purch_return.po_id_id
#                     ).first()

#                     if return_detail:
#                         return_unit_price = return_detail.unit_price
#                         return_credit_payment = purch_return.return_qty * return_unit_price
#                         returned_date = purch_return.returned_date
#                         return_credit_id = purch_return.po_id.po_no

#                         if purch_return.po_id.is_cash:
#                             return_credit_payment_dict_is_cash.setdefault(return_credit_id, 0)
#                             return_credit_payment_dict_is_cash[return_credit_id] += return_credit_payment
#                         else:
#                             return_credit_payment_dict.setdefault(return_credit_id, 0)
#                             return_credit_payment_dict[return_credit_id] += return_credit_payment
                
#                 for return_credit_id, return_credit_payment in return_credit_payment_dict.items():
#                     data.append({
#                         'credit_id': return_credit_id,
#                         'debit_payment': return_credit_payment,
#                         'credit_payment': '0',
#                         'credit_pay_date': returned_date,
#                         'type_of': 'Purchase Order Returned (Credited)'
#                     })

#                 for return_credit_id, return_credit_payment_is_cash in return_credit_payment_dict_is_cash.items():
#                     data.append({
#                         'credit_id': return_credit_id,
#                         'debit_payment': return_credit_payment_is_cash,
#                         'credit_payment': '0',
#                         'credit_pay_date': returned_date,
#                         'type_of': 'Purchase Order Returned (Cash)'
#                     })

#                 # Fetch purchase order return received transactions
#                 purchase_ret_rec_trans = po_return_received_details.objects.filter(
#                     Q(po_id__is_credit=True) | Q(po_id__is_cash=True),  # Filter for both credit and cash transactions
#                     item_id__in=items.objects.all(),
#                     po_id__supplier_id_id=int(supplier_id)
#                 ).select_related('po_id', 'po_id__branch_id')

#                 if branch_id and branch_id.isdigit():
#                     purchase_ret_rec_trans = purchase_ret_rec_trans.filter(po_id__branch_id_id=int(branch_id))

#                 ret_rec_credit_payment_dict = {}
#                 ret_rec_credit_payment_dict_is_cash = {}

#                 for purch_ret_rec in purchase_ret_rec_trans:
#                     return_rec_detail = purchase_orderdtls.objects.filter(
#                         item_id=purch_ret_rec.item_id,
#                         po_id=purch_ret_rec.po_id_id
#                     ).first()

#                     if return_rec_detail:
#                         ret_rec_unit_price = return_rec_detail.unit_price
#                         ret_rec_credit_payment = purch_ret_rec.ret_rec_qty * ret_rec_unit_price
#                         return_received_date = purch_ret_rec.return_received_date
#                         ret_rec_credit_id = purch_ret_rec.po_id.po_no

#                         if purch_ret_rec.po_id.is_cash:
#                             ret_rec_credit_payment_dict_is_cash.setdefault(ret_rec_credit_id, 0)
#                             ret_rec_credit_payment_dict_is_cash[ret_rec_credit_id] += ret_rec_credit_payment
#                         else:
#                             ret_rec_credit_payment_dict.setdefault(ret_rec_credit_id, 0)
#                             ret_rec_credit_payment_dict[ret_rec_credit_id] += ret_rec_credit_payment
                
#                 for ret_rec_credit_id, ret_rec_credit_payment in ret_rec_credit_payment_dict.items():
#                     data.append({
#                         'credit_id': ret_rec_credit_id,
#                         'debit_payment': '0',
#                         'credit_payment': ret_rec_credit_payment,
#                         'credit_pay_date': return_received_date,
#                         'type_of': 'Purchase Order Return Received (Credited)'
#                     })

#                 for ret_rec_credit_id, ret_rec_credit_payment_is_cash in ret_rec_credit_payment_dict_is_cash.items():
#                     data.append({
#                         'credit_id': ret_rec_credit_id,
#                         'debit_payment': '0',
#                         'credit_payment': ret_rec_credit_payment_is_cash,
#                         'credit_pay_date': return_received_date,
#                         'type_of': 'Purchase Order Return Received (Cash)'
#                     })

#                 return JsonResponse(data, safe=False)
#             else:
#                 return JsonResponse({'error': 'Invalid supplier_id'}, status=400)
#         else:
#             return JsonResponse({'error': 'Invalid request'}, status=400)
#     except Exception as e:
#         return JsonResponse({'error': str(e)}, status=500)

@login_required()
def reportCreditManagerAPI(request):
    # Get the supplier_id from the query parameters
    org_id = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')
    supplier_id = request.GET.get('id')

    if org_id:
        org_data = organizationlst.objects.filter(org_id=org_id).first()
    else:
        # Handle case when no supplier_id is provided
        org_data = None
    
    if branch_id:
        branch_data = branchslist.objects.filter(branch_id=branch_id).first()
    else:
        # Handle case when no supplier_id is provided
        branch_data = None

    # Retrieve the supplier object based on the supplier_id
    if supplier_id:
        supplier = suppliers.objects.filter(supplier_id=supplier_id).first()
    else:
        # Handle case when no supplier_id is provided
        supplier = None
    
    context = {
        'org_data': org_data,
        'branch_data': branch_data,
        'supplier': supplier,
    }
    
    return render(request, 'supplier_opening_balance/credit_report.html', context)



# ===================================== Supplier Client Payments =====================================
@login_required()
def supplierClientPaymentsAPI(request):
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

    return render(request, 'supplier_client_payment/supplier_client_payment.html', context)


# get supplier payment dtls
@login_required()
def getSupplierPaymentDtlsDataAPI(request):
    
    if request.method == "GET":
        # Get the organization and registration IDs from the query parameters
        org_id = request.GET.get('org_id')
        supplier_id = request.GET.get('supplier_id')
        start_date_filter = request.GET.get('start_date', '').strip()
        end_date_filter = request.GET.get('end_date', '').strip()

        # Filter the opening balances based on org_id and supplier_id
        paymentDtls = paymentsdtls.objects.filter(is_supplier_party=True).all()

        if org_id:
            paymentDtls = paymentDtls.filter(org_id=org_id)

        if supplier_id:
            paymentDtls = paymentDtls.filter(supplier_id=supplier_id)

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
    

# ------------------------------------------------------------------ GRN / purchase invoice wise supplier payment
def supplier_grn_dues(org_id, supplier_id):
    """Approved Without-GRN purchases of a supplier with what is still owed on each one.

    payable = GRN value (qty x price - dis%) - carrying/lifting cost - returned value   (same as the Suppliers Ledger)
    paid    = cash paid on the GRN itself (paymentsdtls.wo_grn_id) + invoice wise payments (paymentsdtls.grn_ref)
              + older general payments with no GRN, spread on the oldest GRNs first (so the dues add up to the ledger)
    Returns a list of dicts, oldest first."""
    grns = list(without_GRN.objects.filter(id_org=org_id, supplier_id=supplier_id, is_approved=True)
                .order_by('transaction_date', 'wo_grn_id')
                .values('wo_grn_id', 'wo_grn_no', 'invoice_no', 'transaction_date', 'is_credit', 'is_cash', 'carrying_lifting_cost'))
    if not grns:
        return []
    ids = [g['wo_grn_id'] for g in grns]
    net = ExpressionWrapper(F('wo_grn_qty') * F('unit_price') * (1 - Coalesce(F('dis_percentage'), 0.0) / 100.0), output_field=FloatField())
    bill = {r['wo_grn_id']: float(r['t'] or 0) for r in
            without_GRNdtl.objects.filter(wo_grn_id__in=ids).values('wo_grn_id').annotate(t=Sum(net))}
    ret_net = ExpressionWrapper(F('return_qty') * F('unit_price') * (1 - Coalesce(F('dis_percentage'), 0.0) / 100.0), output_field=FloatField())
    ret = {r['wo_grn_id']: float(r['t'] or 0) for r in
           grn_return_details.objects.filter(wo_grn_id__in=ids, is_returned=True).values('wo_grn_id').annotate(t=Sum(ret_net))}
    pays = paymentsdtls.objects.filter(org_id=org_id, supplier_id=supplier_id, is_supplier_party=True)
    on_grn = {r['wo_grn_id']: float(r['t'] or 0) for r in
              pays.filter(wo_grn_id__in=ids).values('wo_grn_id').annotate(t=Sum('pay_amount'))}
    by_ref = {r['grn_ref']: float(r['t'] or 0) for r in
              pays.filter(grn_ref__in=ids).values('grn_ref').annotate(t=Sum('pay_amount'))}
    # general payments (no GRN at all) are spread over the oldest GRNs, like a running account
    general = float(pays.filter(wo_grn_id__isnull=True, grn_ref__isnull=True).aggregate(t=Sum('pay_amount'))['t'] or 0)
    out = []
    for g in grns:
        gid = g['wo_grn_id']
        lifting = float(g['carrying_lifting_cost'] or 0)
        payable = round(bill.get(gid, 0) - lifting - ret.get(gid, 0), 2)
        paid = round(on_grn.get(gid, 0) + by_ref.get(gid, 0), 2)
        adjusted = 0.0
        left = payable - paid
        if general > 0 and left > 0:
            adjusted = round(min(general, left), 2)
            general -= adjusted
        due = round(payable - paid - adjusted, 2)
        out.append({
            'wo_grn_id': gid,
            'wo_grn_no': g['wo_grn_no'],
            'invoice_no': g['invoice_no'] or '',
            'grn_date': g['transaction_date'].strftime('%Y-%m-%d') if g['transaction_date'] else '',
            'grn_type': 'Credit' if g['is_credit'] else 'Cash',
            'bill_amt': round(bill.get(gid, 0), 2),
            'lifting_cost': round(lifting, 2),
            'return_amt': round(ret.get(gid, 0), 2),
            'payable': payable,
            'paid': paid,
            'adjusted': adjusted,
            'due': due,
        })
    return out


@login_required()
def getSupplierGrnDuesAPI(request):
    """GRN / purchase invoice list of the selected client for invoice wise payment (only the ones with due)."""
    org_id = request.GET.get('org_id')
    supplier_id = request.GET.get('supplier_id')
    if not (org_id and str(org_id).isdigit() and supplier_id and str(supplier_id).isdigit()):
        return JsonResponse({'success': True, 'grns': []})
    show_all = request.GET.get('show_all') == '1'
    rows = supplier_grn_dues(int(org_id), int(supplier_id))
    if not show_all:
        rows = [r for r in rows if r['due'] > 0.009]
    return JsonResponse({'success': True, 'grns': rows, 'total_due': round(sum(r['due'] for r in rows if r['due'] > 0), 2)})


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
def getSupplierCashOnHandAPI(request):
    """Cash on hand of the org + branch, shown beside the Cash pay mode."""
    org_id = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')
    if not (org_id and str(org_id).isdigit() and branch_id and str(branch_id).isdigit()):
        return JsonResponse({'success': False, 'on_hand_cash': 0})
    return JsonResponse({'success': True, 'on_hand_cash': _cash_on_hand(int(org_id), int(branch_id))})


def _payment_lines(data, pay_amount):
    """Pay mode lines of one payment: [{'mode', 'amt', 'card_info', 'pay_mob_number', 'pay_reference', 'bank_name'}].
    New form sends pm_mode[] / pm_amount[] ...; an old form sends one pay_mode for the whole amount."""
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


# save Supplier payment data
@login_required()
def saveSupplierPaymentTransactionAPI(request):
    """One supplier payment can be split over several pay modes (e.g. part Cash, part Bkash).
    Each pay mode is saved as its own payment row; with GRN-wise payment the modes are spread over the
    ticked GRNs in order, so every row has one GRN and one pay mode. Cash can not go above cash on hand."""
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id = data.get('filter_org')
    branch_id = data.get('branch_id')
    supplier_id = data.get('supplier_id')
    try:
        pay_amount = round(float(data.get('pay_amount') or 0), 2)
    except (TypeError, ValueError):
        return JsonResponse({'success': False, 'errmsg': 'Invalid Pay Amount.'})
    if pay_amount <= 0:
        return JsonResponse({'success': False, 'errmsg': 'Enter the Pay Amount.'})
    descriptions = data.get('descriptions')
    pay_type = data.get('pay_type')
    comments = data.get('comments')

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
        supp_instance = suppliers.objects.get(supplier_id=supplier_id)
    except suppliers.DoesNotExist:
        resp['errmsg'] = 'Registration not found'
        return JsonResponse(resp)

    modes, err = _payment_lines(data, pay_amount)
    if err:
        return JsonResponse({'success': False, 'errmsg': err})
    # Bank / Mobile Banking account each pay mode is paid from (org / branch of the logged-in user)
    from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
    acc_org, acc_branch = user_org_branch(request.user, org_instance.org_id, branch_instance.branch_id)
    for l in modes:
        try:
            l['bank'], l['mb'], label = resolve_pay_account(acc_org, acc_branch, l['mode'], l.get('pay_account'), required=True)
        except ValueError as e:
            return JsonResponse({'success': False, 'errmsg': '%s: %s' % (PAY_MODE_NAMES.get(l['mode'], ''), e)})
        if label:
            l['bank_name'] = label
    cash_total = round(sum(l['amt'] for l in modes if l['mode'] == 1), 2)

    # GRN / purchase invoice wise payment: checked against each GRN's due
    grn_ids = data.getlist('grn_pay_id[]')
    grn_amts = data.getlist('grn_pay_amt[]')
    grn_lines = []
    if grn_ids:
        if len(grn_ids) != len(grn_amts):
            return JsonResponse({'success': False, 'errmsg': 'GRN payment rows do not match. Please reload the page.'})
        dues = {r['wo_grn_id']: r for r in supplier_grn_dues(org_instance.org_id, supp_instance.supplier_id)}
        for gid, amt in zip(grn_ids, grn_amts):
            try:
                gid = int(gid)
                amt = round(float(amt or 0), 2)
            except (TypeError, ValueError):
                return JsonResponse({'success': False, 'errmsg': 'Invalid GRN payment amount.'})
            if amt <= 0:
                continue
            row = dues.get(gid)
            if not row:
                return JsonResponse({'success': False, 'errmsg': 'GRN not found for this client (or not approved).'})
            if amt > row['due'] + 0.009:
                return JsonResponse({'success': False, 'errmsg': 'GRN %s: pay amount %s is more than its due %s.' % (row['wo_grn_no'], amt, row['due'])})
            grn_lines.append((row, amt))
        if not grn_lines:
            return JsonResponse({'success': False, 'errmsg': 'Enter the pay amount of the selected GRN(s).'})
        total = round(sum(a for _, a in grn_lines), 2)
        if abs(total - pay_amount) > 0.009:
            return JsonResponse({'success': False, 'errmsg': 'Pay Amount (%s) must be the total of the GRN amounts (%s).' % (pay_amount, total)})

    # rows to save: (grn row or None, pay mode line, amount)
    rows = []
    if grn_lines:
        left = [[l, l['amt']] for l in modes]
        k = 0
        for g, need in grn_lines:
            need = round(need, 2)
            while need > 0.009 and k < len(left):
                take = round(min(need, left[k][1]), 2)
                if take > 0:
                    rows.append((g, left[k][0], take))
                need = round(need - take, 2)
                left[k][1] = round(left[k][1] - take, 2)
                if left[k][1] <= 0.009:
                    k += 1
    else:
        rows = [(None, l, l['amt']) for l in modes]

    with transaction.atomic():
        coh = None
        if cash_total > 0:
            coh, _ = cash_on_hands.objects.select_for_update().get_or_create(
                org_id=org_instance, branch_id=branch_instance, defaults={'on_hand_cash': 0})
            on_hand = _cash_on_hand(org_instance, branch_instance)   # sum of all days, today's row is locked above
            if cash_total > on_hand + 0.009:
                return JsonResponse({'success': False, 'errmsg': 'Cash payment %s Tk is more than the cash on hand %s Tk. Pay the rest by another pay mode.' % (cash_total, on_hand)})

        for g, line, amt in rows:
            desc = descriptions
            if g is not None:
                note = 'GRN %s%s' % (g['wo_grn_no'], (' / Inv ' + g['invoice_no']) if g['invoice_no'] else '')
                desc = (note + (': ' + descriptions if descriptions else ''))[:255]
            paymentsdtls(
                org_id=org_instance,
                branch_id=branch_instance,
                supplier_id=supp_instance,
                grn_ref=g['wo_grn_id'] if g is not None else None,
                is_reg_client=False,
                is_supplier_party=True,
                pay_amount=amt,
                descriptions=desc,
                pay_mode=line['mode'],
                pay_type=pay_type,
                comments=comments,
                card_info=line['card_info'],
                pay_mob_number=line['pay_mob_number'],
                pay_reference=line['pay_reference'],
                bank_name=line['bank_name'],
                bank_id=line.get('bank'),
                mb_account_id=line.get('mb'),
                ss_creator=request.user,
                ss_modifier=request.user,
            ).save()

        if coh is not None:
            coh.on_hand_cash = F('on_hand_cash') - cash_total
            coh.save()

    used = ', '.join('%s %s' % (PAY_MODE_NAMES.get(l['mode'], l['mode']), l['amt']) for l in modes)
    msg = 'Saved successfully' + (' (%s GRN)' % len(grn_lines) if grn_lines else '') + (' - ' + used if len(modes) > 1 else '')
    return JsonResponse({'success': True, 'msg': msg})


# =====================================================================
# Supplier/Client Ledger Statement (Supplier/Client Ledger Details Reports page)
# Running ledger: Opening Balance (b/f) before From date, every transaction in
# the range with its own opening / transaction / closing balance, and a period
# summary. Balance = Debit - Credit: minus (Cr.) = payable to supplier,
# plus (Dr.) = advance / receivable from supplier.
# =====================================================================
def _ymd(v):
    """date / datetime / 'YYYY-MM-DD...' string -> 'YYYY-MM-DD' ('' if empty)."""
    if not v:
        return ''
    if hasattr(v, 'strftime'):
        return v.strftime('%Y-%m-%d')
    return str(v)[:10]


def _supplier_ledger_entries(supplier_id, org_id, date_from=None, date_to=None, with_details=True):
    """All ledger entries of one supplier. date_from / date_to are 'YYYY-MM-DD' (inclusive), either may be None.
    with_details=False skips item lines (used to add up the opening balance)."""
    rows = []

    def in_range(field):
        q = {}
        if date_from:
            q[field + '__gte'] = date_from
        if date_to:
            q[field + '__lte'] = date_to
        return q

    # 1) supplier opening balance entries (Supplier Opening Balance page)
    for t in credit_transactions.objects.filter(supplier_id=supplier_id, org_id=org_id, **in_range('credit_pay_date')) \
            .filter(Q(is_debited=True) | Q(is_credited=True)).select_related('branch_id'):
        amt = float(t.credit_payment or 0)
        rows.append({
            'sort': (_ymd(t.credit_pay_date), 0, str(t.credit_id)),
            'trans_date': _ymd(t.credit_pay_date),
            'trans_id': str(t.credit_id),
            'invoice_no': '',
            'pay_mode': '',
            'ac_head': 'Opening Balance (Dr.)' if t.is_debited else 'Opening Balance (Cr.)',
            'sub': t.branch_id.branch_name if (with_details and t.branch_id) else '',
            'description': t.descriptions or '',
            'items': [],
            'carrying_cost': 0,
            'dr': amt if t.is_debited else 0.0,
            'cr': 0.0 if t.is_debited else amt,
        })

    # 2) goods received from supplier without GRN (approved) -> Credit (payable), less carrying / lifting cost
    grn_qs = without_GRN.objects.filter(supplier_id=supplier_id, id_org=org_id, is_approved=True,
                                        **in_range('transaction_date')).select_related('store_id', 'branch_id')
    grns = list(grn_qs)
    grn_lines = defaultdict(list)
    grn_totals = defaultdict(float)
    for it in without_GRNdtl.objects.filter(wo_grn_id__in=[g.wo_grn_id for g in grns]).values(
            'wo_grn_id', 'item_id__item_name', 'item_id__item_uom_id__item_uom_name',
            'wo_grn_qty', 'unit_price', 'dis_percentage').order_by('wo_grndtl_id'):
        qty = float(it['wo_grn_qty'] or 0)
        rate = float(it['unit_price'] or 0)
        dis = float(it['dis_percentage'] or 0)
        grn_totals[it['wo_grn_id']] += qty * rate * (1 - dis / 100.0)
        if with_details:
            grn_lines[it['wo_grn_id']].append({
                'item_name': it['item_id__item_name'], 'uom': it['item_id__item_uom_id__item_uom_name'] or '',
                'qty': qty, 'rate': rate, 'dis': dis,
            })
    for g in grns:
        if g.wo_grn_id not in grn_totals:
            continue  # GRN without any item line (same as the old report)
        cl_cost = float(g.carrying_lifting_cost or 0)
        sub = []
        if with_details:
            if g.store_id:
                sub.append(g.store_id.store_name)
            if g.branch_id and g.branch_id.branch_name:
                sub.append(g.branch_id.branch_name)
        rows.append({
            'sort': (_ymd(g.transaction_date), 1, g.wo_grn_no or ''),
            'trans_date': _ymd(g.transaction_date),
            'trans_id': g.wo_grn_no,
            'invoice_no': g.invoice_no or '',
            'pay_mode': 'Credit' if g.is_credit else 'Cash',
            'ac_head': 'Goods Received - Without GRN (Cr.)' if g.is_credit else 'Goods Received - Without GRN, Cash (Cr.)',
            'sub': ' | '.join(sub),
            'description': (g.remarks or '') if with_details else '',
            'items': grn_lines.get(g.wo_grn_id, []),
            'carrying_cost': cl_cost,
            'dr': 0.0,
            'cr': round(grn_totals[g.wo_grn_id] - cl_cost, 2),
        })

    # 3) goods returned to supplier -> Debit (grouped per GRN + return date)
    ret_qs = grn_return_details.objects.filter(supplier_id=supplier_id, id_org=org_id, is_returned=True)
    if date_from:
        ret_qs = ret_qs.filter(returned_date__gte=date_from)
    if date_to:
        ret_qs = ret_qs.filter(returned_date__lt=date_to + '~')  # '~' sorts after any time part of a date string
    returns = {}
    for r in ret_qs.select_related('wo_grn_id', 'wo_grn_id__store_id', 'item_id', 'item_id__item_uom_id'):
        g = r.wo_grn_id
        rdate = _ymd(r.returned_date)
        key = (r.wo_grn_id_id, rdate)
        if key not in returns:
            returns[key] = {
                'sort': (rdate, 2, g.wo_grn_no if g else ''),
                'trans_date': rdate,
                'trans_id': g.wo_grn_no if g else '',
                'invoice_no': (g.invoice_no or '') if g else '',
                'pay_mode': '',
                'ac_head': 'Goods Returned - Without GRN Return (Dr.)',
                'sub': (g.store_id.store_name if (with_details and g and g.store_id) else ''),
                'description': (r.returned_remarks or '') if with_details else '',
                'item_map': {},
                'carrying_cost': 0,
                'dr': 0.0,
                'cr': 0.0,
            }
        e = returns[key]
        qty = float(r.return_qty or 0)
        rate = float(r.unit_price or 0)
        dis = float(r.dis_percentage or 0)
        e['dr'] += qty * rate * (1 - dis / 100.0)
        if with_details:
            line = e['item_map'].setdefault(r.item_id_id, {
                'item_name': r.item_id.item_name if r.item_id else '',
                'uom': r.item_id.item_uom_id.item_uom_name if (r.item_id and r.item_id.item_uom_id) else '',
                'qty': 0.0, 'rate': rate, 'dis': dis,
            })
            line['qty'] += qty
    for e in returns.values():
        e['items'] = list(e.pop('item_map').values())
        e['dr'] = round(e['dr'], 2)
        rows.append(e)

    # 4) payments made to supplier -> Debit
    pays = list(paymentsdtls.objects.filter(supplier_id=supplier_id, org_id=org_id, is_supplier_party=True,
                                            **in_range('pay_date')).select_related('branch_id'))
    pay_grn_ids = {p.grn_ref or p.wo_grn_id_id for p in pays if (p.grn_ref or p.wo_grn_id_id)}
    pay_grns = {g.wo_grn_id: g for g in without_GRN.objects.filter(wo_grn_id__in=pay_grn_ids)} if with_details else {}
    for p in pays:
        g = pay_grns.get(p.grn_ref or p.wo_grn_id_id)
        sub = []
        if with_details:
            if g:
                sub.append('Against ' + (g.wo_grn_no or '') + (' / Inv ' + g.invoice_no if g.invoice_no else ''))
            if p.branch_id and p.branch_id.branch_name:
                sub.append(p.branch_id.branch_name)
        rows.append({
            'sort': (_ymd(p.pay_date), 3, str(p.pay_id)),
            'trans_date': _ymd(p.pay_date),
            'trans_id': str(p.pay_id),
            'invoice_no': (g.invoice_no or '') if g else '',
            'pay_mode': p.pay_mode or '',
            'ac_head': 'Payment to Supplier (Dr.)',
            'sub': ' | '.join(sub),
            'description': (p.descriptions or '') if with_details else '',
            'items': [],
            'carrying_cost': 0,
            'dr': float(p.pay_amount or 0),
            'cr': 0.0,
        })

    rows.sort(key=lambda x: x['sort'])
    for r in rows:
        r.pop('sort', None)
    return rows


@login_required()
def getSupplierLedgerStatementAPI(request):
    """JSON for the Supplier/Client Ledger Details Reports page.
    GET: supplier_id, org_id, from_date, to_date (YYYY-MM-DD, both optional)."""
    try:
        supplier_id = request.GET.get('supplier_id', '')
        org_id = request.GET.get('org_id', '')
        if not supplier_id.isdigit():
            return JsonResponse({'error': 'Invalid supplier_id'}, status=400)
        if not org_id.isdigit():
            return JsonResponse({'error': 'Invalid org_id'}, status=400)
        supplier_id, org_id = int(supplier_id), int(org_id)

        def _parse(s):
            s = (s or '').strip()
            if not s:
                return None
            return datetime.strptime(s, '%Y-%m-%d').strftime('%Y-%m-%d')
        try:
            from_date = _parse(request.GET.get('from_date'))
            to_date = _parse(request.GET.get('to_date'))
        except ValueError:
            return JsonResponse({'error': 'Invalid date format, use YYYY-MM-DD'}, status=400)
        if from_date and to_date and from_date > to_date:
            from_date, to_date = to_date, from_date

        # Opening balance = everything before From date
        opening = 0.0
        if from_date:
            prev_day = (datetime.strptime(from_date, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
            for r in _supplier_ledger_entries(supplier_id, org_id, None, prev_day, with_details=False):
                opening += r['dr'] - r['cr']
        opening = round(opening, 2)

        rows = _supplier_ledger_entries(supplier_id, org_id, from_date, to_date)
        bal = opening
        total_dr = total_cr = 0.0
        for r in rows:
            r['opening_bal'] = round(bal, 2)
            bal += r['dr'] - r['cr']
            r['closing_bal'] = round(bal, 2)
            total_dr += r['dr']
            total_cr += r['cr']

        # all-time balance up to today (current due), for reference
        current = 0.0
        for r in _supplier_ledger_entries(supplier_id, org_id, None, None, with_details=False):
            current += r['dr'] - r['cr']

        return JsonResponse({
            'from_date': from_date or '',
            'to_date': to_date or '',
            'opening_balance': opening,
            'total_debit': round(total_dr, 2),
            'total_credit': round(total_cr, 2),
            'closing_balance': round(bal, 2),
            'current_balance': round(current, 2),
            'rows': rows,
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
