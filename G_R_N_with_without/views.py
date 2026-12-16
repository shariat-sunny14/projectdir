import sys
import json
import traceback
import logging
from collections import defaultdict
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.utils import timezone
from datetime import datetime
from django.db.models.functions import Coalesce
from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField, Value
from django.db import transaction, IntegrityError
from django.contrib import messages
from bank_statement.cash_on_hands_manage import InvalidAmountError, add_cash_on_hand, subtract_cash_on_hand
from clients_transection.models import paymentsdtls
from item_setup.models import items
from store_setup.models import store
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from organizations.models import branchslist, organizationlst
from stock_list.stock_qty import get_available_qty
from user_auth.utils.notification_data_context import save_notification_data_json
from user_setup.models import access_list
from supplier_setup.models import suppliers
from . models import without_GRN, without_GRNdtl
from stock_list.models import in_stock, stock_lists
from stock_list.stock_service import sync_line
from stock_list.submit_guard import block_double_submit
from stock_list.batch_no import fill_auto_batches
from item_pos.models import invoicedtl_list
from opening_stock.models import opening_stockdtl
from others_setup.models import item_type
logger = logging.getLogger(__name__)
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def without_GRN_listAPI(request):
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
        
    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()
    
    context = {
        'org_list': org_list,
        'billingBtn_access': billingBtn_access
    }
    return render(request, 'G_R_N_with_without/without_grn_list.html', context)


@login_required()
def deleteGRNManagerAPI(request):
    grn_data = {}
    if request.method == 'GET':
        data = request.GET
        wo_grn_id = ''
        if 'wo_grn_id' in data:
            wo_grn_id = data['wo_grn_id']
        if wo_grn_id.isnumeric() and int(wo_grn_id) > 0:
            grn_data = without_GRN.objects.filter(wo_grn_id=wo_grn_id).first()

    context = {
        'grn_data': grn_data,
    }
    return render(request, 'G_R_N_with_without/confirmation.html', context)


@login_required()
def unapprovedGRNManagerAPI(request):
    grn_data = {}
    if request.method == 'GET':
        data = request.GET
        wo_grn_id = ''
        if 'wo_grn_id' in data:
            wo_grn_id = data['wo_grn_id']
        if wo_grn_id.isnumeric() and int(wo_grn_id) > 0:
            grn_data = without_GRN.objects.filter(wo_grn_id=wo_grn_id).first()

    context = {
        'grn_data': grn_data,
    }
    return render(request, 'G_R_N_with_without/unapproved_confirmation.html', context)


@login_required()
@transaction.atomic
def delete_without_grn_details(request):

    wo_grn_id = request.POST.get('wo_grn_id')

    try:
        with transaction.atomic():

            # ── STEP 1 : LOCK ────────────────────────────────────────────────
            grn = without_GRN.objects.select_for_update().get(
                wo_grn_id=wo_grn_id
            )

            # ── STEP 2 : RETURN CHECK ────────────────────────────────────────
            if grn.is_returned:
                return JsonResponse({
                    'success': False,
                    'errmsg': 'This GRN Already Returned, GRN Delete not allowed!...'
                })

            # ── STEP 3 : STOCK REVERSE (only if approved) ────────────────────
            if grn.is_approved:

                grn_details = without_GRNdtl.objects.filter(
                    wo_grn_id=grn
                ).annotate(
                    total_qty=ExpressionWrapper(
                        Coalesce(F('wo_grn_qty'), Value(0.0)) +
                        Coalesce(F('bonus_qty'),  Value(0.0)),
                        output_field=FloatField()
                    )
                )

                for dtl in grn_details:

                    # Approve e row-er nijer store e (+) hoyechilo, tai reverse o oi store theke.
                    # (age grn.store_id theke minus hoto -> row store alada hole mismatch)
                    # sync_line: ei line er joto qty ledger e posted ache shudhu tototai ferot jabe,
                    # double click / 2nd request e kichu hobe na.
                    sync_line(dtl.item_id, dtl.store_id or grn.store_id, 0,
                              source_type='GRN', source_id=grn.wo_grn_id, source_line=dtl.wo_grndtl_id,
                              action='DELETE', legacy_qty=(float(dtl.total_qty or 0) if dtl.is_approved else 0),
                              user=request.user)

                # ── STEP 3.5 : CASH ON HAND REVERSE — approved + is_cash hole ──
                if grn.is_cash:
                    # Delete korar AGE existing payment record(s) theke total
                    # pay_amount ber kore niye ashi (delete hoye gele ar pawa jabe na)
                    total_paid_amount = paymentsdtls.objects.filter(
                        wo_grn_id=grn
                    ).aggregate(
                        total=Coalesce(Sum('pay_amount'), Value(0.0))
                    )['total']

                    print(
                        f"[CASH DEBUG] wo_grn_id={grn.wo_grn_id}, "
                        f"total_paid_amount={total_paid_amount}"
                    )

                    if total_paid_amount and round(total_paid_amount, 2) != 0:
                        try:
                            # Receive korar somoy cash SUBTRACT hoyechilo (supplier ke pay),
                            # tai delete korar somoy seta ADD kore cash ferot dite hobe.
                            result = add_cash_on_hand(
                                org_id=grn.id_org,
                                branch_id=grn.branch_id,
                                amount=round(total_paid_amount, 2)
                            )
                            print(f"[CASH ADDED] date={result.cash_date} day_total={result.on_hand_cash}")
                        except InvalidAmountError as e:
                            logger.error(
                                f"[CASH REVERSE FAILED] wo_grn_id={grn.wo_grn_id}, "
                                f"amount={total_paid_amount}, error={str(e)}"
                            )
                            raise  # rollback everything
                    else:
                        print(f"[CASH SKIPPED] total_paid_amount is 0 for wo_grn_id={grn.wo_grn_id}")

            # ── STEP 4 : DELETE paymentsdtls ─────────────────────────────────
            paymentsdtls.objects.filter(wo_grn_id=grn).delete()

            # ── STEP 5 : DELETE stock_lists ───────────────────────────────────
            stock_lists.objects.filter(wo_grn_id=grn).delete()

            # ── STEP 6 : DELETE without_GRNdtl ───────────────────────────────
            without_GRNdtl.objects.filter(wo_grn_id=grn).delete()

            # ── STEP 7 : DELETE without_GRN header ───────────────────────────
            grn.delete()

        return JsonResponse({
            'success': True,
            'msg': 'GRN Deleted Successfully'
        })

    except without_GRN.DoesNotExist:
        return JsonResponse({
            'success': False,
            'errmsg': 'GRN not found'
        })

    except Exception as e:
        logger.error(f"[DELETE GRN FAILED] wo_grn_id={wo_grn_id}, error={str(e)}")
        return JsonResponse({
            'success': False,
            'errmsg': str(e)
        })

# @login_required()
# @transaction.atomic
# def delete_without_grn_details(request):

#     wo_grn_id = request.POST.get('wo_grn_id')

#     try:
#         with transaction.atomic():

#             # ── STEP 1 : LOCK ────────────────────────────────────────────────
#             grn = without_GRN.objects.select_for_update().get(
#                 wo_grn_id=wo_grn_id
#             )

#             # ── STEP 2 : RETURN CHECK ────────────────────────────────────────
#             if grn.is_returned:
#                 return JsonResponse({
#                     'success': False,
#                     'errmsg': 'This GRN Already Returned, GRN Delete not allowed!...'
#                 })

#             # ── STEP 3 : STOCK REVERSE (only if approved) ────────────────────
#             if grn.is_approved:

#                 grn_details = without_GRNdtl.objects.filter(
#                     wo_grn_id=grn
#                 ).annotate(
#                     total_qty=ExpressionWrapper(
#                         Coalesce(F('wo_grn_qty'), Value(0.0)) +
#                         Coalesce(F('bonus_qty'),  Value(0.0)),
#                         output_field=FloatField()
#                     )
#                 )

#                 for dtl in grn_details:

#                     # ✅ CORRECT
#                     stock = in_stock.objects.select_for_update().filter(
#                         item_id=dtl.item_id,
#                         store_id=grn.store_id
#                     ).first()

#                     if stock:
#                         in_stock.objects.filter(
#                             item_id=dtl.item_id,
#                             store_id=grn.store_id
#                         ).update(stock_qty=F('stock_qty') - dtl.total_qty)
#                     else:
#                         in_stock.objects.create(
#                             item_id=dtl.item_id,
#                             store_id=grn.store_id,
#                             stock_qty=-dtl.total_qty  # নতুন record এ সরাসরি minus qty বসবে
#                         )

#             # ── STEP 4 : DELETE paymentsdtls ─────────────────────────────────
#             paymentsdtls.objects.filter(wo_grn_id=grn).delete()

#             # ── STEP 5 : DELETE stock_lists ───────────────────────────────────
#             stock_lists.objects.filter(wo_grn_id=grn).delete()

#             # ── STEP 6 : DELETE without_GRNdtl ───────────────────────────────
#             without_GRNdtl.objects.filter(wo_grn_id=grn).delete()

#             # ── STEP 7 : DELETE without_GRN header ───────────────────────────
#             grn.delete()

#         return JsonResponse({
#             'success': True,
#             'msg': 'GRN Deleted Successfully'
#         })

#     except without_GRN.DoesNotExist:
#         return JsonResponse({
#             'success': False,
#             'errmsg': 'GRN not found'
#         })

#     except Exception as e:
#         return JsonResponse({
#             'success': False,
#             'errmsg': str(e)
#         })
        
        
@login_required()
@transaction.atomic
def unapprovedWithoutGRNDetailsAPI(request):

    wo_grn_id = request.POST.get('wo_grn_id')

    try:
        with transaction.atomic():

            # ── STEP 1 : LOCK ────────────────────────────────────────────────
            grn = without_GRN.objects.select_for_update().get(
                wo_grn_id=wo_grn_id
            )

            # ── STEP 2 : RETURN CHECK ────────────────────────────────────────
            if grn.is_returned:
                return JsonResponse({
                    'success': False,
                    'errmsg': 'This GRN Already Returned, GRN Unapproved not allowed!...'
                })

            # ── STEP 3 : ALREADY UNAPPROVED CHECK ────────────────────────────
            if not grn.is_approved:
                return JsonResponse({
                    'success': False,
                    'errmsg': 'This GRN is already Unapproved!'
                })

            # ── STEP 4 : STOCK REVERSE ────────────────────────────────────────
            grn_details = without_GRNdtl.objects.filter(
                wo_grn_id=grn
            ).annotate(
                total_qty=ExpressionWrapper(
                    Coalesce(F('wo_grn_qty'), Value(0.0)) +
                    Coalesce(F('bonus_qty'),  Value(0.0)),
                    output_field=FloatField()
                )
            )

            for dtl in grn_details:

                # ✅ CORRECT
                # Approve e row-er nijer store e (+) hoyechilo, tai reverse o oi store theke.
                # (age grn.store_id theke minus hoto -> row store alada hole mismatch)
                # sync_line: ei line er joto qty ledger e posted ache shudhu tototai ferot jabe,
                # double click / 2nd request e kichu hobe na.
                sync_line(dtl.item_id, dtl.store_id or grn.store_id, 0,
                          source_type='GRN', source_id=grn.wo_grn_id, source_line=dtl.wo_grndtl_id,
                          action='UNAPPROVE', legacy_qty=(float(dtl.total_qty or 0) if dtl.is_approved else 0),
                          user=request.user)

            # ── STEP 5 : UPDATE without_GRN header ───────────────────────────
            grn.is_approved    = False
            grn.is_approved_by = None
            grn.approved_date  = None
            grn.save(update_fields=[
                'is_approved',
                'is_approved_by',
                'approved_date'
            ])

            # ── STEP 6 : UPDATE without_GRNdtl lines ─────────────────────────
            without_GRNdtl.objects.filter(wo_grn_id=grn).update(
                is_approved=False,
                approved_date=None
            )

            # ── STEP 7 : UPDATE stock_lists ───────────────────────────────────
            stock_lists.objects.filter(wo_grn_id=grn).update(
                is_approved=False,
                approved_date=None
            )
            
            # ── STEP 8 : CASH ON HAND REVERSE + DELETE paymentsdtls ──────────
            if grn.is_cash:
                # Delete korar AGE existing payment record(s) theke total
                # pay_amount ber kore niye ashi (delete hoye gele ar pawa jabe na)
                existing_payments = paymentsdtls.objects.filter(wo_grn_id=grn)

                total_paid_amount = existing_payments.aggregate(
                    total=Coalesce(Sum('pay_amount'), Value(0.0))
                )['total']

                if total_paid_amount and total_paid_amount != 0:
                    add_cash_on_hand(
                        org_id=grn.id_org,
                        branch_id=grn.branch_id,
                        amount=round(total_paid_amount, 2),
                    )

            # ── STEP 8 : DELETE paymentsdtls ─────────────────────────────────
            deleted_count, _ = paymentsdtls.objects.filter(
                wo_grn_id=grn
            ).delete()

        return JsonResponse({
            'success': True,
            'msg': f'GRN Unapproved Successfully'
        })

    except without_GRN.DoesNotExist:
        return JsonResponse({
            'success': False,
            'errmsg': 'GRN not found'
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'errmsg': str(e)
        })



@login_required()
def getWGRNListDetailsAPI(request):
    user = request.user

    pol_option = request.GET.get('pol_option')
    org_id_wise_filter = request.GET.get('filter_org', '')
    branch_id_wise_filter = request.GET.get('filter_branch', '')
    po_start = request.GET.get('op_start')
    po_end = request.GET.get('op_end')

    filter_kwargs = Q()  # Initialize an empty Q object

    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='GRNDELBTNACCESS',
        is_active=True
    ).exists()

    unapproved_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='GRNUNAPPRVDBTNACCESS',
        is_active=True
    ).exists()

    # Add org_id filter condition only if org_id_wise_filter is not empty
    if org_id_wise_filter:
        filter_kwargs &= Q(id_org=org_id_wise_filter)

    if branch_id_wise_filter:
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)

    # Add is_active filter condition based on typeoption
    if pol_option == 'true':
        filter_kwargs &= Q(is_approved=True)
    elif pol_option in ('false', 'pending'):
        filter_kwargs &= Q(is_approved=False)

    # 'pending' = sob pending approval, date filter chara
    if pol_option == 'pending':
        po_start = None
        po_end = None

    # Add date range filter conditions with validation
    try:
        if po_start:
            start_date = datetime.strptime(po_start, '%Y-%m-%d')
            filter_kwargs &= Q(transaction_date__gte=start_date)
        if po_end:
            end_date = datetime.strptime(po_end, '%Y-%m-%d')
            filter_kwargs &= Q(transaction_date__lte=end_date)
    except ValueError as e:
        return JsonResponse({'error': f'Invalid date format: {e}'}, status=400)

    # Query the data
    wo_grn_data = without_GRN.objects.filter(filter_kwargs)

    # ✅ ── Distinct store_id/store_name per wo_grn_id from without_GRNdtl ──
    # Ekbar e sob wo_grn_id-er jonno joto gulo distinct store row ache,
    # shob fetch kore ekta dict-e map kore felchi: {wo_grn_id: ["Store A", "Store B", ...]}
    grn_ids = list(wo_grn_data.values_list('wo_grn_id', flat=True))

    dtl_store_rows = (
        without_GRNdtl.objects
        .filter(wo_grn_id__in=grn_ids)
        .exclude(store_id__isnull=True)
        .values('wo_grn_id', 'store_id__store_name')
        .distinct()
        .order_by('store_id__store_name')
    )

    store_map = defaultdict(list)
    for row in dtl_store_rows:
        store_map[row['wo_grn_id']].append(row['store_id__store_name'])

    # Prepare response data
    data = []
    for wo_grn_list in wo_grn_data:
        org_name = wo_grn_list.id_org.org_name if wo_grn_list.id_org else None
        branch_name = wo_grn_list.branch_id.branch_name if wo_grn_list.branch_id else None
        suppliers_name = wo_grn_list.supplier_id.supplier_name if wo_grn_list.supplier_id else None
        is_approved_by_first = wo_grn_list.is_approved_by.first_name if wo_grn_list.is_approved_by else ""
        is_approved_by_last = wo_grn_list.is_approved_by.last_name if wo_grn_list.is_approved_by else ""

        # ✅ ── store_id onujayee joto gulo store detail line-e ache, shob comma-separated kore dekhabo ──
        dtl_store_names = store_map.get(wo_grn_list.wo_grn_id, [])
        if dtl_store_names:
            store_name = ", ".join(dtl_store_names)
        else:
            # fallback: kono detail line na thakle, header-level store dekhabe
            store_name = wo_grn_list.store_id.store_name if wo_grn_list.store_id else None

        data.append({
            'wo_grn_id': wo_grn_list.wo_grn_id,
            'wo_grn_no': wo_grn_list.wo_grn_no,
            'transaction_date': wo_grn_list.transaction_date,
            'approved_date': wo_grn_list.approved_date,
            'org_name': org_name,
            'branch_name': branch_name,
            'store_name': store_name,          # ✅ ekhon multiple store comma-separated
            'suppliers_name': suppliers_name,
            'invoice_no': wo_grn_list.invoice_no,
            'invoice_date': wo_grn_list.invoice_date,
            'is_approved': wo_grn_list.is_approved,
            'is_approved_by_first': is_approved_by_first,
            'is_approved_by_last': is_approved_by_last,
            'has_access': has_access,
            'unapproved_access': unapproved_access,
        })

    return JsonResponse({'data': data})


# add receive stock without grn
@login_required()
def recStockwithout_GRNAPI(request, id=0):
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

    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='GRNAPPROVEBTN',
        is_active=True
    ).exists()
    
    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()

    context = {
        'org_list': org_list,
        'has_access': has_access,
        'billingBtn_access': billingBtn_access,
    }

    return render(request, 'G_R_N_with_without/add_rec_stock_withoutgrn.html', context)

# get receive stock without grn list
@login_required()
def get_recStckwithout_GRNAPI(request):
    selected_type_id = request.GET.get('selectedTypeId')
    selected_id_org = request.GET.get('id_org')
    selected_supplier_id = request.GET.get('filter_suppliers')
    query = request.GET.get('query', '')  # Fetch the query term

    # Base query with filters applied more efficiently
    filters = {'is_active': True}

    if selected_type_id and selected_type_id != '1':
        filters['type_id'] = selected_type_id

    if selected_id_org:
        filters['org_id'] = selected_id_org

    # Fetch the data using select_related and prefetch_related for optimization
    item_data = items.objects.filter(**filters).select_related(
        'org_id', 'type_id'
    ).prefetch_related('item_supplierdtl__supplier_id')

    if selected_supplier_id and selected_supplier_id != '1':
        item_data = item_data.filter(item_supplierdtl__supplier_id=selected_supplier_id)

    # Filter items based on the query (item_name contains query term)
    if query:
        item_data = item_data.filter(Q(item_name__icontains=query) | Q(item_no__icontains=query))

    # Using values to avoid object instantiation
    item_data = item_data.values('item_id', 'item_no', 'item_name')

    # Paginate the results
    paginator = Paginator(item_data, 200)  # 200 items per page
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    # Prepare response
    item_with_grandQty = list(page_obj)  # Convert page_obj to list

    return JsonResponse({'data': item_with_grandQty})


# get receive stock without grn list details
@login_required()
def get_recStockwithout_grn_details(request):
    if request.method == 'GET' and 'selectedItem' in request.GET:
        selected_item_id = request.GET.get('selectedItem')
        store_id = request.GET.get('store_id')
        org_id = request.GET.get('selected_id_org')
        
        try:
            selected_item = items.objects.get(item_id=selected_item_id, org_id=org_id)

            item_details = []
            
            available_qty = get_available_qty(item_id=selected_item, store_id=store_id, org_id=org_id)

            item_details.append({
                'item_id': selected_item.item_id,
                'item_no': selected_item.item_no,
                'type_name': selected_item.type_id.type_name if selected_item.type_id else '',
                'uom_name': selected_item.item_uom_id.item_uom_name if selected_item.item_uom_id else '',
                'grandQty': available_qty,
                'purchase_price': selected_item.purchase_price,
                'sales_price': selected_item.sales_price,
                'item_name': selected_item.item_name,
            })

            return JsonResponse({'data': item_details})
        except items.DoesNotExist:
            return JsonResponse({'error': 'Item not found'}, status=404)
    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)


# edit/update receive stock without grn
@login_required()
def edit_recStockwithout_GRNAPI(request, wo_grn_id=None):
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

    # Get all active items
    item_data = items.objects.filter(is_active=True).all()

    wogrn_Data = without_GRN.objects.get(pk=wo_grn_id) if wo_grn_id else None
    # print(wogrn_Data.store_id, wogrn_Data.id_org)

    # Query without_GRNdtl records related to the withgrnData
    wogrndtl_data = without_GRNdtl.objects.filter(wo_grn_id=wogrn_Data).all()

    item_with_wogrnDtls = []

    for item in item_data:
        store_instance = wogrn_Data.store_id_id if wogrn_Data else None   # _id suffix → raw PK
        org_instance = wogrn_Data.id_org_id if wogrn_Data else None       # _id suffix → raw PK

        wogrn_dtls = None
        item_instance = None
        available_qty = None

        for dtls in wogrndtl_data:
            if dtls.item_id == item:
                wogrn_dtls = dtls
                item_instance = items.objects.get(item_id=dtls.item_id.item_id)
                available_qty = get_available_qty(
                    item_id=item_instance,
                    store_id=store_instance,
                    org_id=org_instance
                )
                break

        if wogrn_dtls:
            item_with_wogrnDtls.append({
                'grandQty': available_qty,
                'wogrn_dtls': wogrn_dtls,
            })

    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='GRNAPPROVEBTN',
        is_active=True
    ).exists()

    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()

    context = {
        'org_list': org_list,
        'item_with_wogrnDtls': item_with_wogrnDtls,
        'wogrn_Data': wogrn_Data,
        'has_access': has_access,
        'billingBtn_access': billingBtn_access,
    }

    return render(request, 'G_R_N_with_without/edit_rec_stock_withoutgrn.html', context)


@login_required()
def exsit_receiveStockWogrnAPI(request):
    resp = {'status': 'failed', 'msg': ''}
    data = request.POST

    store_id = data.get("store_id")
    id_org = data.get("id_org")
    item_ids = data.getlist('item_ids[]')
    item_batch_name = data.getlist('item_batch')

    store_instance = store.objects.get(store_id=store_id)
    org_instance = organizationlst.objects.get(org_id=id_org)

    # Create a list to store error messages for existing items
    existing_items_err_msgs = []

    if org_instance.is_grn_without_batch == False:
        for item_id, item_batch in zip(item_ids, item_batch_name):
            # Fetch the item associated with the item_id
            item_instance = items.objects.get(item_id=item_id)

            # Check if an item with the same item_id exists in without_GRNdtl
            if without_GRNdtl.objects.filter(Q(item_id=item_instance) & Q(store_id=store_instance) & Q(item_batch__iexact=item_batch)).exists():
                errmsg = f"This Item: '{item_instance.item_name}' is already exists in Batch: '{item_batch}' and Store: '{store_instance.store_name}' Please.. Change the 'Batch' Name ..."
                existing_items_err_msgs.append(errmsg)

        # Check if there are any existing items
        if existing_items_err_msgs:
            # If there are existing items, return an error response
            resp['msg'] = ', '.join(existing_items_err_msgs)
        else:
            resp['status'] = 'success'
    else:
        resp['status'] = 'success'

    return JsonResponse(resp)


def safe_float(val):
    try:
        if val in [None, '', 'null']:
            return 0.0
        return float(val)
    except:
        return 0.0

@login_required()
@block_double_submit()   # double click e 2 ta document (2x stock) hobe na
def receiveStockWogrnAPI(request):
    resp = {'status': 'failed', 'errmsg': 'Failed ...'}
    data = request.POST

    id_org              = data.get("org")
    branch_id           = data.get("branchs")
    supplier_id         = data.get("supplier")
    is_approved_by_user = data.get('is_approved_by_user_id')
    is_credit           = data.get('is_credit', False)
    is_cash             = data.get('is_cash', False)
    carrying_lifting_cost = data.get("carrying_lifting_cost")

    # ✅ Header-level main store (id_current_store theke)
    main_store_id = data.get('current_store')

    # ✅ row-wise store_id list (prottek item-er jonno alada store)
    row_store_ids    = data.getlist('row_store_id[]')
    item_ids         = data.getlist('item_id[]')
    item_qtys        = data.getlist('item_qty[]')
    bonus_qtys       = data.getlist('bonus_qty[]')
    item_prices      = data.getlist('item_price[]')
    dis_percentages  = data.getlist('dis_percentage[]')
    item_batchs      = data.getlist('item_batchs[]')
    item_exp_dates   = data.getlist('item_exp_dates[]')
    is_approved      = data['is_approved']

    invoice_no   = data.get('invoice_no') or None
    invoice_date = data.get('invoice_date') or None
    if invoice_date == '':
        invoice_date = None

    # ── Validation ────────────────────────────────────────────────────────
    if not item_ids:
        resp['errmsg'] = 'Add Atleast 1 (One) Item First!..'
        return HttpResponse(json.dumps(resp), content_type="application/json")

    if not row_store_ids or len(row_store_ids) != len(item_ids):
        resp['errmsg'] = 'Store information missing or mismatched for one or more items.'
        return HttpResponse(json.dumps(resp), content_type="application/json")

    if not main_store_id:
        resp['errmsg'] = 'Current Store is required.'
        return HttpResponse(json.dumps(resp), content_type="application/json")

    org_instance = organizationlst.objects.get(org_id=id_org)

    # ── Auto Batch No: blank / preview (TBB-...) box gets a unique number reserved now ──
    # (before the duplicate check, so the check sees the real number). Qty is not touched.
    item_batchs = fill_auto_batches(item_batchs, item_ids, row_store_ids)

    # ── Batch duplicate check (row-wise store onujayee) ──────────────────────
    existing_items_err_msgs = []

    if org_instance.is_grn_without_batch == False:
        for item_id, item_batch_value, item_store_id in zip(item_ids, item_batchs, row_store_ids):
            item_instance         = items.objects.get(item_id=item_id, org_id=id_org)
            store_instance_check  = store.objects.get(store_id=item_store_id)

            if without_GRNdtl.objects.filter(
                Q(item_id=item_instance) &
                Q(store_id=store_instance_check) &
                Q(item_batch__iexact=item_batch_value)
            ).exists():
                errmsg = (
                    f"This Item: '{item_instance.item_name}' is already exists in "
                    f"this Batch No: '{item_batch_value}' and Store: '{store_instance_check.store_name}' "
                    f"Please.. Change the 'Batch No' ..."
                )
                existing_items_err_msgs.append(errmsg)

        if existing_items_err_msgs:
            return JsonResponse({'success': False, 'errmsg': ', '.join(existing_items_err_msgs)})

    try:
        with transaction.atomic():

            # ── User check ────────────────────────────────────────────────────
            try:
                user_instance = None
                if is_approved_by_user:
                    user_instance = User.objects.get(user_id=is_approved_by_user)
            except User.DoesNotExist:
                return JsonResponse(
                    {'errmsg': 'User with the provided ID does not exist.'}, status=400
                )

            if not (id_org and branch_id):
                resp['errmsg'] = 'User is not associated with an organization or branch.'
                return HttpResponse(json.dumps(resp), content_type="application/json")

            try:
                org_instance      = organizationlst.objects.get(org_id=id_org)
                branch_instance   = branchslist.objects.get(branch_id=branch_id)
                supplier_instance = suppliers.objects.get(supplier_id=supplier_id)
                main_store_instance = store.objects.get(store_id=main_store_id)

                # ── carrying/lifting cost ─────────────────────────────────────
                if not carrying_lifting_cost:
                    carrying_lifting_cost = 0
                else:
                    try:
                        carrying_lifting_cost = float(carrying_lifting_cost)
                    except ValueError:
                        carrying_lifting_cost = 0

                # ✅ ── 1. Save without_GRN (header) — EKTA e wo_grn_id shob item-er jonno ──
                receiveGRNstock = without_GRN(
                    id_org=org_instance,
                    branch_id=branch_instance,
                    supplier_id=supplier_instance,
                    is_cash=is_cash,
                    is_credit=is_credit,
                    store_id=main_store_instance,   # header-level main store
                    transaction_date=data['transaction_date'],
                    carrying_lifting_cost=carrying_lifting_cost,
                    invoice_no=invoice_no,
                    invoice_date=invoice_date,
                    is_approved=is_approved,
                    is_approved_by=user_instance,
                    approved_date=data['approved_date'],
                    remarks=data['remarks'],
                    ss_creator=request.user
                )
                receiveGRNstock.save()

                # ✅ ── 2. Save without_GRNdtl (lines) — prottek line-er nijer store_id diye ──
                grand_pay_amount = 0.0

                for item_id, item_price, dis_percentage, qty, bonus_qty, batch, exp_dates, item_store_id in zip(
                    item_ids, item_prices, dis_percentages,
                    item_qtys, bonus_qtys, item_batchs, item_exp_dates, row_store_ids
                ):
                    item_instance  = items.objects.get(item_id=item_id)
                    row_store_instance = store.objects.get(store_id=item_store_id)

                    if org_instance.is_grn_without_batch == False:
                        if batch in [None, '']:
                            resp['errmsg'] = f"Batch No is required for Item: '{item_instance.item_name}'"
                            transaction.set_rollback(True)   # age ager row gulo (+stock) commit hoye jeto
                            return JsonResponse(resp)

                    if exp_dates in [None, '']:
                        exp_dates = None

                    rec_qty       = safe_float(qty)
                    rec_dis_perc  = safe_float(dis_percentage)
                    rec_bonus_qty = safe_float(bonus_qty)
                    rec_price     = safe_float(item_price)
                    total_qty     = rec_qty + rec_bonus_qty

                    # ✅ pay_amount calculation per row
                    total_amt         = rec_qty * rec_price
                    total_dis_percent = rec_dis_perc / 100.0
                    total_dis_amt     = total_amt * total_dis_percent
                    row_totalAmount   = total_amt - total_dis_amt
                    grand_pay_amount += row_totalAmount

                    # Save detail line — nijer (row-wise) store_id diye
                    receiveGRNstockDtl = without_GRNdtl(
                        unit_price=rec_price,
                        dis_percentage=rec_dis_perc,
                        wo_grn_qty=rec_qty,
                        bonus_qty=rec_bonus_qty,
                        item_batch=batch,
                        item_exp_date=exp_dates,
                        item_id=item_instance,
                        wo_grn_id=receiveGRNstock,        # ✅ shob line-e SAME header
                        store_id=row_store_instance,       # ✅ row-wise store
                        supplier_id=supplier_instance,
                        wo_grn_date=receiveGRNstock.transaction_date,
                        is_approved=receiveGRNstock.is_approved,
                        approved_date=receiveGRNstock.approved_date,
                        ss_creator=request.user
                    )
                    receiveGRNstockDtl.save()

                    # Save stock_lists — row-wise store diye
                    stock_data = stock_lists(
                        wo_grn_id=receiveGRNstock,
                        wo_grndtl_id=receiveGRNstockDtl,
                        stock_qty=total_qty,
                        item_batch=batch,
                        item_exp_date=exp_dates,
                        item_id=item_instance,
                        store_id=row_store_instance,       # ✅ row-wise store
                        recon_type=True,
                        is_approved=receiveGRNstock.is_approved,
                        approved_date=receiveGRNstock.approved_date,
                        ss_creator=request.user
                    )
                    stock_data.save()

                    # Update in_stock — row-wise store diye
                    if is_approved == '1':
                        sync_line(item_instance, row_store_instance, float(total_qty),
                                  source_type='GRN', source_id=receiveGRNstock.wo_grn_id,
                                  source_line=receiveGRNstockDtl.wo_grndtl_id,
                                  action='APPROVE', user=request.user)

                # ── 3. ✅ paymentsdtls insert (is_cash=True & is_approved='1') ──────
                if str(is_cash) in ['true', 'True', '1', 'on'] and is_approved == '1':

                    already_paid = paymentsdtls.objects.filter(
                        wo_grn_id=receiveGRNstock
                    ).exists()

                    grand_amount = grand_pay_amount - float(carrying_lifting_cost)

                    if not already_paid:
                        with transaction.atomic():
                            pay_record = paymentsdtls(
                                org_id=org_instance,
                                branch_id=branch_instance,
                                supplier_id=supplier_instance,
                                wo_grn_id=receiveGRNstock,
                                is_supplier_party=True,
                                is_reg_client=False,
                                pay_amount=round(grand_amount, 2),
                                descriptions='Without GRN Cash Collections',
                                pay_mode='1',
                                pay_type='6',
                                ss_creator=request.user,
                                ss_modifier=request.user,
                            )
                            pay_record.save()

                            paymentsdtls.objects.filter(pay_id=pay_record.pay_id).update(
                                pay_date=receiveGRNstock.transaction_date
                            )

                            subtract_cash_on_hand(
                                org_id=org_instance,
                                branch_id=branch_instance,
                                amount=round(grand_amount, 2),
                                allow_negative=True
                            )

                # ── 4. Notification update ────────────────────────────────────
                save_notification_data_json()

                resp['status'] = 'success'
                return JsonResponse({'success': True, 'msg': 'Successful'})

            except organizationlst.DoesNotExist:
                resp['errmsg'] = 'Organization associated with the user does not exist.'
            except branchslist.DoesNotExist:
                resp['errmsg'] = 'Branch associated with the user does not exist.'
            except suppliers.DoesNotExist:
                resp['errmsg'] = 'Suppliers Not Selected... Please Select First!..'
            except store.DoesNotExist:
                resp['errmsg'] = 'One of the selected stores does not exist.'

    except Exception as e:
        print("Error:", str(e))
        resp['status'] = 'failed'
        resp['errmsg']  = str(e)

    return HttpResponse(json.dumps(resp), content_type="application/json")

# def receiveStockWogrnAPI(request):
#     resp = {'status': 'failed', 'errmsg': 'Failed ...'}
#     data = request.POST

#     id_org = data.get("org")
#     branch_id = data.get("branchs")
#     store_id =data.get("current_store")
#     supplier_id = data.get("supplier")
#     is_approved_by_user = data.get('is_approved_by_user_id')
#     is_credit = data.get('is_credit', False)
#     is_cash = data.get('is_cash', False)
#     carrying_lifting_cost = data.get("carrying_lifting_cost")

#     item_ids = data.getlist('item_id[]')
#     item_qtys = data.getlist('item_qty[]')
#     bonus_qtys = data.getlist('bonus_qty[]')
#     item_prices = data.getlist('item_price[]')
#     dis_percentages = data.getlist('dis_percentage[]')
#     item_batchs = data.getlist('item_batchs[]')
#     item_exp_dates = data.getlist('item_exp_dates[]')
#     is_approved = data['is_approved']
    
#     # Handle invoice_no and invoice_date with fallback to None
#     invoice_no = data.get('invoice_no') or None
#     invoice_date = data.get('invoice_date') or None
#     if invoice_date == '':
#         invoice_date = None  # Set empty string to None

#     store_instance = store.objects.get(store_id=store_id)
#     org_instance = organizationlst.objects.get(org_id=id_org)
    
#     # Create a list to store error messages for existing items
#     existing_items_err_msgs = []

#     if org_instance.is_grn_without_batch == False:
#         for item_id, item_batch_value in zip(item_ids, item_batchs):
#             # Fetch the item associated with the item_id
#             item_instance = items.objects.get(item_id=item_id, org_id=id_org)

#             # Check if an item with the same item_id exists in opening_stockdtl
#             if without_GRNdtl.objects.filter(Q(item_id=item_instance) & Q(store_id=store_instance) & Q(item_batch__iexact=item_batch_value)).exists():
#                 errmsg = f"This Item: '{item_instance.item_name}' is already exists in this Batch No: '{item_batch_value}' and Store: '{store_instance.store_name}' Please.. Change the 'Batch No' ..."
#                 existing_items_err_msgs.append(errmsg)

#         # Check if there are any existing items
#         if existing_items_err_msgs:
#             # If there are existing items, return an error response
#             return JsonResponse({'success': False, 'errmsg': ', '.join(existing_items_err_msgs)})

#     try:
#         with transaction.atomic():
#             try:
#                 # Check if the user exists
#                 user_instance = None
#                 if is_approved_by_user:
#                     user_instance = User.objects.get(user_id=is_approved_by_user)
#             except User.DoesNotExist:
#                 return JsonResponse({'errmsg': 'User with the provided ID does not exist.'}, status=400)
            
#             if id_org and branch_id:
#                 try:
#                     org_instance = organizationlst.objects.get(org_id=id_org)
#                     branch_instance = branchslist.objects.get(branch_id=branch_id)
#                     supplier_instance = suppliers.objects.get(supplier_id=supplier_id)
                    
#                     if not carrying_lifting_cost:  # catches None, '', or '0'
#                         carrying_lifting_cost = 0
#                     else:
#                         try:
#                             carrying_lifting_cost = float(carrying_lifting_cost)
#                         except ValueError:
#                             carrying_lifting_cost = 0
                            
#                     # receive an without_GRN instance
#                     receiveGRNstock = without_GRN(
#                         id_org=org_instance,
#                         branch_id=branch_instance,
#                         supplier_id=supplier_instance,
#                         is_cash=is_cash,
#                         is_credit=is_credit,
#                         store_id=store_instance,
#                         transaction_date=data['transaction_date'],
#                         carrying_lifting_cost=carrying_lifting_cost,
#                         invoice_no=invoice_no,
#                         invoice_date=invoice_date,
#                         is_approved=is_approved,
#                         is_approved_by=user_instance,
#                         approved_date=data['approved_date'],
#                         remarks=data['remarks'],
#                         ss_creator=request.user
#                     )
#                     receiveGRNstock.save()

#                     # receive without_GRNdtl instances for each item
#                     for item_id, item_price, dis_percentage, qty, bonus_qty, batch, exp_dates in zip(item_ids, item_prices, dis_percentages, item_qtys, bonus_qtys, item_batchs, item_exp_dates):
#                         item_instance = items.objects.get(item_id=item_id)
                        
#                         if org_instance.is_grn_without_batch == False:
#                             if batch in [None, '']:
#                                 resp['errmsg'] = f"Batch No is required for Item: '{item_instance.item_name}'"
#                                 return JsonResponse(resp)

#                         # Handle null or empty expiration dates
#                         if exp_dates in [None, '']:
#                             exp_dates = None  # Set to None for empty values

#                         rec_qty = safe_float(qty)
#                         rec_dis_perc = safe_float(dis_percentage)
#                         rec_bonus_qty = safe_float(bonus_qty)
                                
#                         total_qty = (rec_qty + rec_bonus_qty)

#                         receiveGRNstockDtl = without_GRNdtl(
#                             unit_price=item_price,
#                             dis_percentage=rec_dis_perc,
#                             wo_grn_qty=rec_qty,
#                             bonus_qty=rec_bonus_qty,
#                             item_batch=batch,
#                             item_exp_date=exp_dates,
#                             item_id=item_instance,
#                             wo_grn_id=receiveGRNstock,
#                             store_id=store_instance,
#                             supplier_id=supplier_instance,
#                             wo_grn_date=receiveGRNstock.transaction_date,
#                             is_approved=receiveGRNstock.is_approved,
#                             approved_date=receiveGRNstock.approved_date,
#                             ss_creator=request.user
#                         )
#                         receiveGRNstockDtl.save()

#                         stock_data = stock_lists(
#                             wo_grn_id=receiveGRNstock,
#                             wo_grndtl_id=receiveGRNstockDtl,
#                             stock_qty=total_qty,
#                             item_batch=batch,
#                             item_exp_date=exp_dates,
#                             item_id=item_instance,
#                             store_id=store_instance,
#                             recon_type=True, #recon_type=True is adding item in stock list
#                             is_approved=receiveGRNstock.is_approved,
#                             approved_date=receiveGRNstock.approved_date,
#                             ss_creator=request.user
#                         )
#                         stock_data.save()

#                         # Check if item and store combination exists in in_stock
#                         approved_status = receiveGRNstock.is_approved
                        
#                         if approved_status == '1':
#                             in_stock_obj, created = in_stock.objects.get_or_create(
#                                 item_id=item_instance,
#                                 store_id=store_instance,
#                                 defaults={
#                                     'stock_qty': total_qty,
#                                 }
#                             )
#                             if not created:
#                                 # If the record exists, update the stock_qty
#                                 in_stock_obj.stock_qty += float(total_qty)
#                                 in_stock_obj.save()
                        
#                     # Update notification JSON after invoice save
#                     save_notification_data_json()


#                     resp['status'] = 'success'
#                     return JsonResponse({'success': True, 'msg': 'Successful'})

#                 except organizationlst.DoesNotExist:
#                     resp['errmsg'] = 'Organization associated with the user does not exist.'
#                 except branchslist.DoesNotExist:
#                     resp['errmsg'] = 'Branch associated with the user does not exist.'
#                 except suppliers.DoesNotExist:
#                     resp['errmsg'] = 'Suppliers Not Selected... Please Select First!..'
#             else:
#                 resp['errmsg'] = 'User is not associated with an organization or branch.'
#     except Exception as e:
#         print("Error:", str(e))
#         resp['status'] = 'failed'

#     return HttpResponse(json.dumps(resp), content_type="application/json")


# ─────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────
def to_bool(value):
    """
    Normalize any POST-supplied value (checkbox 'on', 'true', '1', bool, etc.)
    into a real Python bool. This is the single source of truth for boolean
    fields in this view, so BooleanField.save() never chokes on a raw string.
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in ('1', 'true', 'on', 'yes', 't', 'y')
 
 
def to_float(value, field_label, item_label=None):
    """
    Safely convert a value to float, raising a clear, specific error message
    (instead of a bare ValueError that gets swallowed into a generic
    'Transaction not submitted.' response).
    """
    if value in (None, ''):
        value = 0
    try:
        return float(value)
    except (TypeError, ValueError):
        target = f" for item '{item_label}'" if item_label else ""
        raise ValueError(f"Invalid {field_label}{target}: '{value}' is not a valid number.")
 
 
def parse_date(value):
    """
    Safely parse a date string coming from POST data into a date object,
    instead of relying on Django's ORM to silently accept/reject a raw
    string on save().
    """
    if not value:
        return None
    if isinstance(value, str):
        for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%m/%d/%Y'):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
        # Could not parse in any known format
        raise ValueError(f"Invalid date format: '{value}'")
    return value
 
 
def safe_update_or_create(model, lookup, defaults):
    """
    ✅ FIX for: "get() returned more than one <Model> -- it returned N!"

    update_or_create() internally runs a .get(**lookup) to decide whether to
    update or insert. If the lookup key isn't actually unique in the table
    (e.g. old data saved before batch-level uniqueness was enforced, or a
    stale duplicate from a previous bug), .get() raises MultipleObjectsReturned
    and the whole transaction dies.

    This helper never calls .get() directly. It instead:
      - 0 matches  -> create a new row
      - 1 match    -> update that row
      - 2+ matches -> keep the oldest (lowest pk) row, RELINK any rows in
                      other tables that have a ForeignKey pointing at the
                      duplicates over to the kept row, delete the now-unreferenced
                      duplicates, then update the row that's kept.

    ✅ FIX (this revision): the original version deleted duplicate rows
    directly without checking for inbound foreign keys. For without_GRNdtl,
    stock_lists.wo_grndtl_id points at it — and even though that FK is
    declared on_delete=DO_NOTHING in Django, Django's DO_NOTHING only means
    "don't emit cleanup SQL"; it does NOT change the actual database
    constraint, which is still created as ON DELETE NO ACTION. So deleting
    a without_GRNdtl row that a stock_lists row still references raised:

        "update or delete on table ... violates foreign key constraint
         ... is still referenced from table 'stock_list_stock_lists'"

    The fix below walks model._meta.related_objects (Django's reverse-FK
    registry) to find every model/field that could reference this one,
    and bulk-updates those FKs to point at `keep` BEFORE deleting the
    duplicates. This is generic — it will protect against this same class
    of crash for any model this helper is used on, not just without_GRNdtl.
    """
    pk_field = model._meta.pk.name
    matches = list(model.objects.filter(**lookup).order_by(pk_field))

    if len(matches) == 0:
        obj = model.objects.create(**lookup, **defaults)
        return obj, True

    keep = matches[0]

    if len(matches) > 1:
        dup_objs = matches[1:]
        dup_pks = [getattr(m, pk_field) for m in dup_objs]

        # ── Relink inbound FKs from every related model onto `keep` ──────
        # e.g. stock_lists.wo_grndtl_id, or anything else that FKs to this
        # model, so the duplicate rows become unreferenced and safe to drop.
        for rel in model._meta.related_objects:
            related_model = rel.related_model
            fk_name = rel.field.name  # e.g. 'wo_grndtl_id' on stock_lists

            try:
                updated = related_model.objects.filter(
                    **{f"{fk_name}_id__in": dup_pks}
                ).update(**{fk_name: keep})
            except IntegrityError as ie:
                # A unique constraint on (fk, other_field) in the related
                # table could theoretically collide when two duplicates'
                # children both get repointed to the same `keep` row.
                # Surface this clearly instead of letting it blow up as a
                # generic transaction failure.
                raise ValueError(
                    f"Could not merge duplicate '{model.__name__}' rows "
                    f"(pks {dup_pks}): relinking '{related_model.__name__}."
                    f"{fk_name}' hit a conflict ({ie}). Manual cleanup of "
                    f"duplicate rows for lookup {lookup} is required."
                )

        # ── Now safe to delete the duplicates: nothing references them ───
        model.objects.filter(**{f"{pk_field}__in": dup_pks}).delete()

    for field, value in defaults.items():
        setattr(keep, field, value)
    keep.save()
    return keep, False
 
 
# ─────────────────────────────────────────────────────────────────────────
# View
# ─────────────────────────────────────────────────────────────────────────
@login_required()
def edit_receiveStockWogrnAPI(request):
    resp = {'success': False, 'errmsg': 'Fails'}
    data = request.POST

    wo_grn_id = data.get('wo_grn_id')

    # ── Guard: wo_grn_id missing entirely ──
    if not wo_grn_id or not str(wo_grn_id).isnumeric() or int(wo_grn_id) <= 0:
        resp['errmsg'] = 'A valid wo_grn_id is required.'
        return HttpResponse(json.dumps(resp), content_type="application/json")

    id_org              = data.get("org")
    branch_id           = data.get("branchs")
    main_store_id        = data.get("current_store")   # ✅ header-level main store
    supplier_id         = data.get("supplier")
    is_approved_by_user = data.get('is_approved_by_user_id')

    # ✅ normalize all booleans up front, once, consistently.
    is_credit    = to_bool(data.get('is_credit', False))
    is_cash      = to_bool(data.get('is_cash', False))
    is_approved  = to_bool(data.get('is_approved', False))

    carrying_lifting_cost = data.get("carrying_lifting_cost")
    item_prices     = data.getlist('item_price[]')
    dis_percentages = data.getlist('dis_percentage[]')
    item_ids        = data.getlist('item_id[]')
    item_qtys       = data.getlist('item_qty[]')
    bonus_qtys      = data.getlist('bonus_qty[]')
    item_batchs     = data.getlist('item_batchs[]')
    item_exp_dates  = data.getlist('item_exp_dates[]')

    # ✅ row-wise store_id list (prottek item-er jonno alada store)
    row_store_ids   = data.getlist('row_store_id[]')
    # saved line id of each row ('' for a newly added row). Used to move a saved
    # line to another store (store change from the list) instead of making a 2nd line.
    row_dtl_ids     = data.getlist('row_dtl_id[]')

    invoice_no   = data.get('invoice_no') or None
    invoice_date = data.get('invoice_date') or None
    if invoice_date == '':
        invoice_date = None

    # ✅ validate that all the parallel lists are the same length,
    # instead of letting zip() silently drop rows on mismatch.
    row_lists = {
        'item_price[]': item_prices,
        'dis_percentage[]': dis_percentages,
        'item_id[]': item_ids,
        'item_qty[]': item_qtys,
        'bonus_qty[]': bonus_qtys,
        'item_batchs[]': item_batchs,
        'item_exp_dates[]': item_exp_dates,
        'row_store_id[]': row_store_ids,          # ✅ include in the check
    }
    lengths = {name: len(lst) for name, lst in row_lists.items()}
    if len(set(lengths.values())) > 1:
        resp['errmsg'] = f"Mismatched row counts in submitted item data: {lengths}"
        return JsonResponse(resp)

    if not row_store_ids:
        resp['errmsg'] = 'Store information missing for one or more items.'
        return JsonResponse(resp)

    if not main_store_id:
        resp['errmsg'] = 'Current Store is required.'
        return JsonResponse(resp)

    # ✅ reject duplicate (item_id, batch, store) pairs within THIS submission.
    # store shomonnoy kora holo, karon ekhon item+batch unique per store,
    # shob store mile na (row-wise store thakle same item+batch different
    # store-e thakte pare, tai store include kora holo).
    seen_item_batch_store = set()
    for _item_id, _batch, _store_id in zip(item_ids, item_batchs, row_store_ids):
        triple = (_item_id, (_batch or '').strip().lower(), _store_id)
        if triple in seen_item_batch_store:
            resp['errmsg'] = (
                f"Item ID '{_item_id}' with batch '{_batch}' in Store ID '{_store_id}' "
                f"was submitted more than once in this request. Please merge duplicate rows before submitting."
            )
            return JsonResponse(resp)
        seen_item_batch_store.add(triple)

    # ── User check ────────────────────────────────────────────────────────
    try:
        user_instance = None
        if is_approved_by_user:
            user_instance = User.objects.get(user_id=is_approved_by_user)
    except User.DoesNotExist:
        return JsonResponse(
            {'errmsg': 'User with the provided ID does not exist.'}, status=400
        )

    try:
        main_store_instance = store.objects.get(store_id=main_store_id)   # ✅ header store
        org_instance         = organizationlst.objects.get(org_id=id_org)
        branch_instance      = branchslist.objects.get(branch_id=branch_id)
        supplier_instance    = suppliers.objects.get(supplier_id=supplier_id)
        receiveGRNstock      = without_GRN.objects.get(wo_grn_id=wo_grn_id)
    except (store.DoesNotExist, organizationlst.DoesNotExist,
            branchslist.DoesNotExist, suppliers.DoesNotExist,
            without_GRN.DoesNotExist) as e:
        resp['errmsg'] = f"Lookup failed: {str(e)}"
        return JsonResponse(resp)

    # ── Auto Batch No for newly added rows only ──────────────────────────────
    # Line already saved in this GRN (same item + store + batch) keeps its batch, so the
    # update below still finds the same line (no new line, no double stock). Qty is not touched.
    if not receiveGRNstock.is_approved:
        existing_batches = {
            (str(i), str(st or ''), (b or '').strip().lower())
            for i, st, b in without_GRNdtl.objects.filter(wo_grn_id=receiveGRNstock)
                                                  .values_list('item_id', 'store_id', 'item_batch')
        }
        item_batchs = fill_auto_batches(item_batchs, item_ids, row_store_ids, existing=existing_batches)

    # ✅ pre-fetch row-wise store instances (ekbar e shob store lookup kore fela,
    # jate loop-er bhitor baar baar DB hit na hoy)
    unique_store_ids = set(row_store_ids)
    row_store_instances = {}
    for sid in unique_store_ids:
        try:
            row_store_instances[sid] = store.objects.get(store_id=sid)
        except store.DoesNotExist:
            resp['errmsg'] = f"Store with ID '{sid}' does not exist."
            return JsonResponse(resp)

    # ── Batch duplicate check (row-wise store onujayee) ─────────────────────
    if org_instance.is_grn_without_batch == False:
        for item_id, item_batch_value, item_store_id in zip(item_ids, item_batchs, row_store_ids):
            try:
                item_value = items.objects.get(item_id=item_id, org_id=id_org)
            except items.DoesNotExist:
                resp['errmsg'] = f"Item with ID '{item_id}' does not exist for this organization."
                return JsonResponse(resp)

            row_store_instance_check = row_store_instances[item_store_id]

            existing_items = without_GRNdtl.objects.filter(
                Q(item_id=item_value) &
                Q(store_id=row_store_instance_check) &          # ✅ row-wise store
                Q(item_batch__iexact=item_batch_value)
            ).exclude(wo_grn_id=receiveGRNstock)

            if existing_items.exists():
                errmsg = (
                    f"This Item: '{item_value.item_name}' is already exists in "
                    f"this Batch No: '{item_batch_value}' and Store: "
                    f"'{row_store_instance_check.store_name}' Plz Change the Batch No..."
                )
                return JsonResponse({'success': False, 'errmsg': errmsg})

    # ── Already approved guard ────────────────────────────────────────────
    if receiveGRNstock.is_approved:
        return JsonResponse({'success': False, 'errmsg': 'Already Approved!'})

    # ── carrying/lifting cost ───────────────────────────────────────────────
    carrying_lifting_cost = to_float(carrying_lifting_cost, "carrying_lifting_cost") if carrying_lifting_cost else 0.0

    try:
        with transaction.atomic():

            # ── 0. Lock header + approve check AGAIN inside the transaction ──
            # Double click / 2 jon eki shathe approve korle 2nd request ekhane
            # wait korbe, tarpor 'Already Approved' pabe (stock 2 bar barbe na).
            receiveGRNstock = without_GRN.objects.select_for_update().get(wo_grn_id=receiveGRNstock.wo_grn_id)
            if receiveGRNstock.is_approved:
                return JsonResponse({'success': False, 'errmsg': 'Already Approved!'})

            # ── 1. Update without_GRN header (main/header-level store) ────────
            receiveGRNstock.store_id              = main_store_instance   # ✅ header store
            receiveGRNstock.id_org                = org_instance
            receiveGRNstock.branch_id             = branch_instance
            receiveGRNstock.supplier_id           = supplier_instance
            receiveGRNstock.transaction_date      = parse_date(data.get('transaction_date'))
            receiveGRNstock.carrying_lifting_cost = carrying_lifting_cost
            receiveGRNstock.invoice_no            = invoice_no
            receiveGRNstock.invoice_date          = parse_date(invoice_date)
            receiveGRNstock.is_approved           = is_approved
            receiveGRNstock.is_approved_by        = user_instance
            receiveGRNstock.approved_date         = data.get('approved_date')
            receiveGRNstock.remarks               = data.get('remarks') or ''
            receiveGRNstock.is_credit             = is_credit
            receiveGRNstock.is_cash               = is_cash
            receiveGRNstock.ss_modifier           = request.user
            receiveGRNstock.save()

            # ── 1b. Store changed from the list (row / store group "move") ──
            # The saved line + its stock row get the new store, so the update below
            # finds the same line again (no duplicate line, no double stock).
            if len(row_dtl_ids) == len(item_ids):
                for dtl_id, item_store_id, batch_val in zip(row_dtl_ids, row_store_ids, item_batchs):
                    dtl_id = (dtl_id or '').strip()
                    if not dtl_id.isdigit():
                        continue
                    moved_dtl = without_GRNdtl.objects.filter(
                        wo_grndtl_id=int(dtl_id), wo_grn_id=receiveGRNstock
                    ).first()
                    if not moved_dtl or str(moved_dtl.store_id_id) == str(item_store_id):
                        continue
                    new_store = row_store_instances[item_store_id]
                    clash = without_GRNdtl.objects.filter(
                        wo_grn_id=receiveGRNstock,
                        item_id=moved_dtl.item_id,
                        store_id=new_store,
                        item_batch__iexact=(moved_dtl.item_batch or ''),
                    ).exclude(wo_grndtl_id=moved_dtl.wo_grndtl_id)
                    if clash.exists():
                        raise ValueError(
                            f"Item '{moved_dtl.item_id.item_name}' (Batch '{moved_dtl.item_batch}') "
                            f"already ache Store '{new_store.store_name}' e. Duplicate line muche abar Update din."
                        )
                    moved_dtl.store_id = new_store
                    moved_dtl.save(update_fields=['store_id'])
                    stock_lists.objects.filter(wo_grndtl_id=moved_dtl).update(store_id=new_store)

            # ── 2. Update detail lines + stock + in_stock (row-wise store) ────
            grand_pay_amount = 0.0

            for item_id, item_price, dis_percentage, qty, bonus_qty, batch, exp_dates, item_store_id in zip(
                item_ids, item_prices, dis_percentages,
                item_qtys, bonus_qtys, item_batchs, item_exp_dates, row_store_ids
            ):
                try:
                    item_instance = items.objects.get(item_id=item_id)
                except items.DoesNotExist:
                    raise ValueError(f"Item with ID '{item_id}' does not exist.")

                row_store_instance = row_store_instances[item_store_id]   # ✅ row-wise store

                if org_instance.is_grn_without_batch == False:
                    if batch in (None, ''):
                        raise ValueError(f"Batch No is required for Item: '{item_instance.item_name}'")

                rec_qty       = to_float(qty, "quantity", item_instance.item_name)
                rec_dis_perc  = to_float(dis_percentage, "discount percentage", item_instance.item_name)
                rec_price     = to_float(item_price, "unit price", item_instance.item_name)
                rec_bonus_qty = to_float(bonus_qty, "bonus quantity", item_instance.item_name) if bonus_qty else 0.0

                total_qty = rec_qty + rec_bonus_qty

                # pay_amount calculation per row
                total_amt         = rec_qty * rec_price
                total_dis_percent = rec_dis_perc / 100.0
                total_dis_amt     = total_amt * total_dis_percent
                row_totalAmount   = total_amt - total_dis_amt
                grand_pay_amount += row_totalAmount

                parsed_exp_date = parse_date(exp_dates) if exp_dates else None

                # ✅ lookup key includes item_batch + row-wise store_id.
                # Ekta item er multiple batch/store combination thakte pare,
                # tai (wo_grn_id, item_id) alone jothesto na.
                dtl_lookup = {
                    'wo_grn_id': receiveGRNstock,
                    'item_id':   item_instance,
                    'item_batch': batch,
                    'store_id':  row_store_instance,      # ✅ row-wise store included in lookup
                }
                receiveGRNstockDtl, _ = safe_update_or_create(
                    without_GRNdtl,
                    dtl_lookup,
                    defaults={
                        'wo_grn_qty':     rec_qty,
                        'bonus_qty':      rec_bonus_qty,
                        'item_exp_date':  parsed_exp_date,
                        'unit_price':     rec_price,
                        'dis_percentage': rec_dis_perc,
                        'wo_grn_date':    receiveGRNstock.transaction_date,
                        'is_approved':    is_approved,
                        'approved_date':  receiveGRNstock.approved_date,
                        'ss_modifier':    request.user,
                    }
                )

                # Update or create stock_lists — keyed on the specific detail
                # row (wo_grndtl_id), row-wise store diye.
                stock_lookup = {
                    'wo_grn_id':     receiveGRNstock,
                    'wo_grndtl_id':  receiveGRNstockDtl,
                    'item_id':       item_instance,
                }
                stock_data, _ = safe_update_or_create(
                    stock_lists,
                    stock_lookup,
                    defaults={
                        'stock_qty':     total_qty,
                        'item_batch':    batch,
                        'item_exp_date': parsed_exp_date,
                        'store_id':      row_store_instance,     # ✅ row-wise store
                        'recon_type':    True,
                        'is_approved':   is_approved,
                        'approved_date': receiveGRNstock.approved_date,
                        'ss_modifier':   request.user,
                    }
                )

                # Update in_stock — row-wise store diye, real bool compare
                if is_approved:
                    sync_line(item_instance, row_store_instance, float(total_qty),
                              source_type='GRN', source_id=receiveGRNstock.wo_grn_id,
                              source_line=receiveGRNstockDtl.wo_grndtl_id,
                              action='APPROVE', user=request.user)

            # ── 3. paymentsdtls update_or_create ───────────────────────────
            if is_cash and is_approved:
                with transaction.atomic():
                    grand_amount = grand_pay_amount - carrying_lifting_cost

                    pay_record, _ = paymentsdtls.objects.update_or_create(
                        wo_grn_id=receiveGRNstock,
                        defaults={
                            'org_id':            org_instance,
                            'branch_id':         branch_instance,
                            'supplier_id':       supplier_instance,
                            'is_supplier_party': True,
                            'is_reg_client':     False,
                            'pay_amount':        round(grand_amount, 2),
                            'descriptions':      'Without GRN Cash Collections',
                            'pay_mode':          '1',
                            'pay_type':          '6',
                            'ss_modifier':       request.user,
                            'ss_creator':        request.user,
                        }
                    )

                    # pay_date override: auto_now_add bypass
                    paymentsdtls.objects.filter(pay_id=pay_record.pay_id).update(
                        pay_date=receiveGRNstock.transaction_date
                    )

                    # cash_on_hand update — Cash out hocche, tai subtract
                    subtract_cash_on_hand(
                        org_id=org_instance,
                        branch_id=branch_instance,
                        amount=round(grand_amount, 2),
                        allow_negative=True
                    )

            else:
                # is_cash False or not approved → remove any prior cash payment
                paymentsdtls.objects.filter(wo_grn_id=receiveGRNstock).delete()

            # ── 4. Notification update ──────────────────────────────────────
            save_notification_data_json()

            resp['success'] = True
            return JsonResponse({'success': True, 'msg': 'Successful'})

    except ValueError as ve:
        return JsonResponse({'success': False, 'errmsg': str(ve)}, status=400)

    except Exception as inner_e:
        traceback.print_exc()
        return JsonResponse(
            {'success': False, 'errmsg': f'Transaction not submitted: {str(inner_e)}'},
            status=400
        )


# def edit_receiveStockWogrnAPI(request):
#     resp = {'success': False, 'errmsg': 'Fails'}
#     data = request.POST

#     wo_grn_id = data.get('wo_grn_id')

#     if wo_grn_id.isnumeric() and int(wo_grn_id) > 0:
#         id_org = data.get("org")
#         branch_id = data.get("branchs")
#         store_id = data.get("current_store")
#         supplier_id = data.get("supplier")
#         is_approved_by_user = data.get('is_approved_by_user_id')
#         is_credit = data.get('is_credit', False)
#         is_cash = data.get('is_cash', False)
#         carrying_lifting_cost = data.get("carrying_lifting_cost")
#         item_prices = data.getlist('item_price[]')
#         dis_percentages = data.getlist('dis_percentage[]')
#         item_ids = data.getlist('item_id[]')
#         item_qtys = data.getlist('item_qty[]')
#         bonus_qtys = data.getlist('bonus_qty[]')
#         item_batchs = data.getlist('item_batchs[]')
#         item_exp_dates = data.getlist('item_exp_dates[]')
#         is_approved = data.get('is_approved', False)
        
#         # Handle invoice_no and invoice_date with fallback to None
#         invoice_no = data.get('invoice_no') or None
#         invoice_date = data.get('invoice_date') or None
#         if invoice_date == '':
#             invoice_date = None  # Set empty string to None

#         try:
#             # Check if the user exists
#             user_instance = None
#             if is_approved_by_user:
#                 user_instance = User.objects.get(user_id=is_approved_by_user)
#         except User.DoesNotExist:
#             return JsonResponse({'errmsg': 'User with the provided ID does not exist.'}, status=400)

#         try:
#             store_instance = store.objects.get(store_id=store_id)
#             org_instance = organizationlst.objects.get(org_id=id_org)
#             branch_instance = branchslist.objects.get(branch_id=branch_id)
#             supplier_instance = suppliers.objects.get(supplier_id=supplier_id)
#             receiveGRNstock = without_GRN.objects.get(wo_grn_id=wo_grn_id)

#             if org_instance.is_grn_without_batch == False:
#                 for item_id, item_batch_value in zip(item_ids, item_batchs):
#                     # Fetch the item associated with the item_id
#                     item_value = items.objects.get(item_id=item_id, org_id=id_org)

#                     # Check if the same combination of item_id, store_id, and item_batch exists in without_GRNdtl for another wo_grn_id
#                     existing_items = without_GRNdtl.objects.filter(
#                         Q(item_id=item_value) & Q(store_id=store_instance) & Q(item_batch__iexact=item_batch_value)
#                     ).exclude(wo_grn_id=receiveGRNstock)

#                     if existing_items.exists():
#                         errmsg = f"This Item: '{item_value.item_name}' is already exists in this Batch No: '{item_batch_value}' and Store: '{store_instance.store_name}' Plz Change the Batch No..."
#                         return JsonResponse({'success': False, 'errmsg': errmsg})

#             # If it's already approved
#             if receiveGRNstock.is_approved:
#                 return JsonResponse({'success': False, 'errmsg': 'Already Approved!'})
            
#             if not carrying_lifting_cost:  # catches None, '', or '0'
#                 carrying_lifting_cost = 0
#             else:
#                 try:
#                     carrying_lifting_cost = float(carrying_lifting_cost)
#                 except ValueError:
#                     carrying_lifting_cost = 0

#             try:
#                 with transaction.atomic():
#                     # Update the without_GRN instance
#                     receiveGRNstock.store_id = store_instance
#                     receiveGRNstock.id_org = org_instance
#                     receiveGRNstock.branch_id = branch_instance
#                     receiveGRNstock.supplier_id = supplier_instance
#                     receiveGRNstock.transaction_date = data.get('transaction_date')
#                     receiveGRNstock.carrying_lifting_cost=carrying_lifting_cost
#                     receiveGRNstock.invoice_no = invoice_no
#                     receiveGRNstock.invoice_date = invoice_date
#                     receiveGRNstock.is_approved = is_approved
#                     receiveGRNstock.is_approved_by = user_instance
#                     receiveGRNstock.approved_date = data.get('approved_date')
#                     receiveGRNstock.remarks = data.get('remarks') or ''
#                     receiveGRNstock.is_credit = is_credit
#                     receiveGRNstock.is_cash = is_cash
#                     receiveGRNstock.ss_modifier = request.user
#                     receiveGRNstock.save()

#                     # Update or create without_GRNdtl instances for each item
#                     for item_id, item_price, dis_percentage, qty, bonus_qty, batch, exp_dates in zip(item_ids, item_prices, dis_percentages, item_qtys, bonus_qtys, item_batchs, item_exp_dates):
#                         item_instance = items.objects.get(item_id=item_id)
                        
#                         if org_instance.is_grn_without_batch == False:
#                             if batch in [None, '']:
#                                 resp['errmsg'] = f"Batch No is required for Item: '{item_instance.item_name}'"
#                                 return JsonResponse(resp)

#                         rec_qty = float(qty)
#                         rec_dis_perc = float(dis_percentage)
                        
#                         if not bonus_qty:  # catches None, '', or '0'
#                             rec_bonus_qty = 0
#                         else:
#                             try:
#                                 rec_bonus_qty = float(bonus_qty)
#                             except ValueError:
#                                 rec_bonus_qty = 0
                                
#                         total_qty = rec_qty + rec_bonus_qty

#                         receiveGRNstockDtl, created = without_GRNdtl.objects.update_or_create(
#                             wo_grn_id=receiveGRNstock,
#                             item_id=item_instance,
#                             defaults={
#                                 'wo_grn_qty': rec_qty,
#                                 'bonus_qty': rec_bonus_qty,
#                                 'item_batch': batch,
#                                 'item_exp_date': exp_dates or None,  # Handle empty string for item_exp_date
#                                 'store_id': store_instance,
#                                 'unit_price': item_price,
#                                 'dis_percentage': rec_dis_perc,
#                                 'wo_grn_date': receiveGRNstock.transaction_date,
#                                 'is_approved': receiveGRNstock.is_approved,
#                                 'approved_date': receiveGRNstock.approved_date,
#                                 'ss_modifier': request.user,
#                             }
#                         )

#                         # Save the without_GRNdtl instance
#                         receiveGRNstockDtl.save()

#                         # Update or create stock_lists
#                         stock_data, created = stock_lists.objects.update_or_create(
#                             wo_grn_id=receiveGRNstock,
#                             wo_grndtl_id=receiveGRNstockDtl,
#                             item_id=item_instance,
#                             defaults={
#                                 'stock_qty': total_qty,
#                                 'item_batch': batch,
#                                 'item_exp_date': exp_dates or None,  # Handle empty string for item_exp_date
#                                 'store_id': store_instance,
#                                 'recon_type' : True, #recon_type=True is adding item in stock list
#                                 'is_approved': receiveGRNstock.is_approved,
#                                 'approved_date': receiveGRNstock.approved_date,
#                                 'ss_modifier': request.user
#                             }
#                         )

#                         # Save the stock_lists instance
#                         stock_data.save()

#                         # Check if item and store combination exists in in_stock
#                         approved_status = receiveGRNstock.is_approved
                        
#                         # Check if item and store combination exists in in_stock
#                         if approved_status == '1':
#                             in_stock_obj, created = in_stock.objects.get_or_create(
#                                 item_id=item_instance,
#                                 store_id=store_instance,
#                                 defaults={
#                                     'stock_qty': total_qty,
#                                 }
#                             )
#                             if not created:
#                                 # If the record exists, update the stock_qty
#                                 in_stock_obj.stock_qty += float(total_qty)
#                                 in_stock_obj.save()
#                     # Update notification JSON after invoice save
#                     save_notification_data_json()


#                     resp['success'] = True
#                     return JsonResponse({'success': True, 'msg': 'Successful'})
#             except User.DoesNotExist:
#                 return JsonResponse({'errmsg': 'Transjection not submit.'}, status=400)
#         except Exception as e:
#             print("Error:", str(e))
#             resp['errmsg'] = str(e)

#     return HttpResponse(json.dumps(resp), content_type="application/json")


# Report without grn
@login_required()
def reportWithoutGRNAPI(request, wo_grn_id=None):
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
    
    
    # Get all active items
    item_data = items.objects.filter(is_active=True).all()

    wogrn_Data = without_GRN.objects.get(pk=wo_grn_id) if wo_grn_id else None

    # Query without_GRNdtl records related to the withgrnData
    wogrndtl_data = without_GRNdtl.objects.filter(wo_grn_id=wogrn_Data).all()

    item_with_wogrnDtls = []

    for item in item_data:
        store_instance = wogrn_Data.store_id_id if wogrn_Data else None
        org_instance = wogrn_Data.id_org_id if wogrn_Data else None
        
        # Find the associated grn_dtls for this item
        wogrn_dtls = None
        item_instance = None
        available_qty = None
        
        for dtls in wogrndtl_data:
            if dtls.item_id == item:
                wogrn_dtls = dtls
                item_instance = items.objects.get(item_id=dtls.item_id.item_id)
                available_qty = get_available_qty(
                    item_id=item_instance,
                    store_id=store_instance,
                    org_id=org_instance
                )
                break
        if wogrn_dtls:
            item_with_wogrnDtls.append({
                'grandQty': available_qty,
                'wogrn_dtls': wogrn_dtls,
            })

    context = {
        'org_list': org_list,
        'item_with_wogrnDtls': item_with_wogrnDtls,
        'wogrn_Data': wogrn_Data,
    }

    return render(request, 'G_R_N_with_without/report_without_grn.html', context)


@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def delete_wo_grn(request, wo_grndtl_id):
    if request.method == 'DELETE':
        try:
            # Get the wo_grndtl instance using wo_grndtl_id
            wo_grndtl = without_GRNdtl.objects.get(wo_grndtl_id=wo_grndtl_id)

            # Approved GRN er line delete korle stock e already (+) ache, kintu
            # delete e kono (-) hoto na -> stock beshi dekhato. Tai block.
            if wo_grndtl.is_approved or (wo_grndtl.wo_grn_id and wo_grndtl.wo_grn_id.is_approved):
                return JsonResponse({'success': False, 'errmsg': 'Approved GRN item delete kora jabe na. Age Unapprove korun.'})

            # Delete records related to the specified wo_grndtl
            # Make sure to use the correct model relationships
            stock_data = stock_lists.objects.filter(wo_grndtl_id=wo_grndtl)
            stock_data.delete()
            wo_grndtl.delete()

            return JsonResponse({'success': True, 'msg': f'Successfully deleted'})
        except without_GRNdtl.DoesNotExist:
            return JsonResponse({'success': False, 'errmsg': f'wo_grndtl_id {wo_grndtl_id} not found.'})
    return JsonResponse({'success': False, 'errmsg': 'Invalid request method.'})


# ==================================================================
@login_required()
def grnAppDetailsReportsAPI(request):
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
    return render(request, 'G_R_N_with_without/grn_details_approve_report/grn_app_details_report.html', context)


@login_required()
def grnAppSummaryReportsAPI(request):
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
    return render(request, 'G_R_N_with_without/grn_details_approve_report/grn_app_summary_report.html', context)


# get GRN Details transaction Details
@login_required()
def getGRNAppDetailsReportsDataAPI(request):
    try:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            org_id = request.GET.get('org_id')
            op_starts = request.GET.get('op_start')
            op_ends = request.GET.get('op_end')

            start_date, end_date = None, None

            # Parse and validate date inputs
            if op_starts and op_ends:
                try:
                    start_date = datetime.strptime(op_starts, '%Y-%m-%d').date()
                    end_date = datetime.strptime(op_ends, '%Y-%m-%d').date()
                except ValueError:
                    return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD.'}, status=400)
                
            if not org_id:
                return JsonResponse({'error': 'Missing org_id'}, status=400)

            grn_purchases = without_GRN.objects.filter(id_org=org_id, is_approved=True, transaction_date__range=(start_date, end_date))
            if not grn_purchases.exists():
                return JsonResponse({'message': 'No Without GRN found for this organization.'}, status=200)

            data = []
            for grn_data in grn_purchases:
                pur_details = []
                grand_grn_total = 0
                branch_name = grn_data.branch_id.branch_name

                grn_details = without_GRNdtl.objects.filter(wo_grn_id=grn_data)

                for grndetail in grn_details:
                    total_amount = grndetail.unit_price * grndetail.wo_grn_qty
                    # dis_percent = grndetail.dis_percentage or 0
                    # total_dis_amt = total_amount * (dis_percent / 100)
                    # row_total_amount = total_amount - total_dis_amt
                    # grand_grn_total += row_total_amount
                    grand_grn_total += total_amount

                    pur_details.append({
                        'item_id': grndetail.item_id.item_id,
                        'item_name': grndetail.item_id.item_name,
                        'uom': grndetail.item_id.item_uom_id.item_uom_name,
                        'sales_rate': grndetail.unit_price,
                        'qty': grndetail.wo_grn_qty,
                        # 'dis_perc': dis_percent,
                    })

                # if grn_data.is_credit and grand_grn_total > 0:
                data.append({
                    'trans_id': grn_data.wo_grn_id,
                    'trans_no': grn_data.wo_grn_no,
                    'clients_name': grn_data.supplier_id.supplier_name if grn_data.supplier_id else '',
                    'invoice_date': grn_data.invoice_date if grn_data.invoice_date else '',
                    'trans_date': grn_data.transaction_date,
                    'branch': branch_name,
                    'trns_amt': grand_grn_total,
                    'details_data': pur_details,
                })

            data = sorted(data, key=lambda x: x['trans_date'], reverse=True)
            return JsonResponse(data, safe=False)

        return JsonResponse({'error': 'Invalid request'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
    

# get GRN Summary transaction Details
@login_required()
def getGRNAppSummaryReportsDataAPI(request):
    try:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            org_id = request.GET.get('org_id')
            op_starts = request.GET.get('op_start')
            op_ends = request.GET.get('op_end')

            if not org_id:
                return JsonResponse({'error': 'Missing org_id'}, status=400)

            start_date, end_date = None, None
            if op_starts and op_ends:
                try:
                    start_date = datetime.strptime(op_starts, '%Y-%m-%d').date()
                    end_date = datetime.strptime(op_ends, '%Y-%m-%d').date()
                except ValueError:
                    return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD.'}, status=400)

            grn_purchases = without_GRN.objects.filter(
                id_org=org_id, is_approved=True, transaction_date__range=(start_date, end_date)
            )

            if not grn_purchases.exists():
                return JsonResponse({'message': 'No Without GRN found for this organization.'}, status=200)

            data = {}
            
            for grn_data in grn_purchases:
                transaction_date = grn_data.transaction_date.strftime('%Y-%m-%d')  # Convert date to string for JSON

                grn_details = without_GRNdtl.objects.filter(wo_grn_id=grn_data)
                item_summary = grn_details.values('item_id').annotate(total_qty=Sum('wo_grn_qty'))

                if transaction_date not in data:
                    data[transaction_date] = {}

                for item in item_summary:
                    item_id = item['item_id']
                    if item_id not in data[transaction_date]:
                        item_obj = items.objects.get(pk=item_id)
                        data[transaction_date][item_id] = {
                            'item_id': item_id,
                            'item_name': item_obj.item_name,
                            'uom': item_obj.item_uom_id.item_uom_name if item_obj.item_uom_id else '',
                            'total_qty': 0  # Initialize total_qty
                        }
                    
                    data[transaction_date][item_id]['total_qty'] += item['total_qty']

            # Convert data to required JSON format
            response_data = []
            for trans_date, items_dict in sorted(data.items(), reverse=True):
                response_data.append({
                    'trans_date': trans_date,
                    'details_data': list(items_dict.values())
                })

            return JsonResponse(response_data, safe=False)

        return JsonResponse({'error': 'Invalid request'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
