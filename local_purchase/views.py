import sys
import json
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.utils import timezone
from datetime import datetime
from django.db.models.functions import Coalesce
from django.db import transaction, IntegrityError
from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField, Value
from django.contrib import messages
from item_setup.models import items
from store_setup.models import store
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from organizations.models import branchslist, organizationlst
from stock_list.stock_qty import get_available_qty
from registrations.models import in_registrations
from local_purchase.models import local_purchase, local_purchasedtl
from bank_statement.models import cash_on_hands
from user_auth.utils.notification_data_context import save_notification_data_json
from user_setup.models import access_list
from supplier_setup.models import suppliers
from stock_list.models import in_stock, stock_lists
from stock_list.stock_service import sync_line
from stock_list.submit_guard import block_double_submit
from stock_list.batch_no import fill_auto_batches
from item_pos.models import invoicedtl_list
from opening_stock.models import opening_stockdtl
from others_setup.models import item_type
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def localPurchaselistManagerAPI(request):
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
        'billingBtn_access': billingBtn_access,
    }
    return render(request, 'local_purchase/local_purchase_list.html', context)


@login_required()
def localPurchaseApprovallistAPI(request):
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
        'billingBtn_access': billingBtn_access,
    }
    return render(request, 'local_purchase/local_purchase_app/local_purchase_approval_list.html', context)


@login_required()
def lpOrgWiseDetailsReportsAPI(request):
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
        'billingBtn_access': billingBtn_access,
    }
    return render(request, 'local_purchase/local_purchase_app/local_purchase_org_details_report.html', context)


@login_required()
def deleteLPManagerAPI(request):
    lp_data = {}
    if request.method == 'GET':
        data = request.GET
        lp_id = ''
        if 'lp_id' in data:
            lp_id = data['lp_id']
        if lp_id.isnumeric() and int(lp_id) > 0:
            lp_data = local_purchase.objects.filter(lp_id=lp_id).first()

    context = {
        'lp_data': lp_data,
    }
    return render(request, 'local_purchase/confirmation.html', context)


@login_required()
def unapprovedLPManagerAPI(request):
    lp_data = {}
    if request.method == 'GET':
        data = request.GET
        lp_id = ''
        if 'lp_id' in data:
            lp_id = data['lp_id']
        if lp_id.isnumeric() and int(lp_id) > 0:
            lp_data = local_purchase.objects.filter(lp_id=lp_id).first()

    context = {
        'lp_data': lp_data,
    }
    return render(request, 'local_purchase/unapproved_confirmation.html', context)


@login_required()
@transaction.atomic
def delete_local_purchase_detailsAPI(request):

    lp_id = request.POST.get('lp_id')

    if not lp_id:
        return JsonResponse({
            'success': False,
            'errmsg': 'LP ID is required'
        })

    try:

        # ── STEP 1 : LOCK HEADER ─────────────────────────────
        lp_data = local_purchase.objects.select_for_update().get(
            lp_id=lp_id
        )

        # ── STEP 2 : RETURN CHECK ───────────────────────────
        if lp_data.is_returned:
            return JsonResponse({
                'success': False,
                'errmsg': 'This Local Purchase already returned. Delete not allowed!'
            })

        # ── STEP 3 : GET DETAILS WITH LOCK ──────────────────
        lp_details = local_purchasedtl.objects.select_for_update().filter(
            lp_id=lp_data
        )

        # ── STEP 4 : STOCK REVERSE (ONLY APPROVED) ──────────
        if lp_data.is_approved:

            for dtl in lp_details:

                qty = dtl.lp_rec_qty or 0

                # ledger e ei line er joto (+) posted ache, shudhu tototai (-) hobe; 2nd request e 0
                sync_line(dtl.item_id, lp_data.store_id, 0,
                          source_type='LP', source_id=lp_data.lp_id, source_line=dtl.lp_dtl_id,
                          action='DELETE', legacy_qty=(float(qty) if dtl.is_approved else 0),
                          user=request.user)

        # ── STEP 5 : DELETE STOCK LISTS ─────────────────────
        stock_lists.objects.filter(
            lp_id=lp_data
        ).delete()

        # ── STEP 6 : DELETE DETAILS ─────────────────────────
        lp_details.delete()

        # ── STEP 7 : DELETE HEADER ──────────────────────────
        lp_data.delete()

        return JsonResponse({
            'success': True,
            'msg': 'Local Purchase Deleted Successfully'
        })

    except local_purchase.DoesNotExist:

        return JsonResponse({
            'success': False,
            'errmsg': 'Local Purchase not found'
        })

    except Exception as e:

        transaction.set_rollback(True)

        return JsonResponse({
            'success': False,
            'errmsg': str(e)
        })
        
        
@login_required()
@transaction.atomic
def unapprovedLocalPurchaseDetailsAPI(request):

    lp_id = request.POST.get('lp_id')

    if not lp_id:
        return JsonResponse({
            'success': False,
            'errmsg': 'LP ID is required'
        })

    try:

        # ── STEP 1 : LOCK HEADER ─────────────────────────
        lp_data = local_purchase.objects.select_for_update().get(
            lp_id=lp_id
        )

        # ── STEP 2 : RETURN CHECK ───────────────────────
        if lp_data.is_returned:
            return JsonResponse({
                'success': False,
                'errmsg': 'This Local Purchase already returned. Unapprove not allowed!'
            })

        # ── STEP 3 : ALREADY UNAPPROVED CHECK ───────────
        if not lp_data.is_approved:
            return JsonResponse({
                'success': False,
                'errmsg': 'This Local Purchase is already unapproved!'
            })

        # ── STEP 4 : GET DETAILS WITH LOCK ──────────────
        lp_details = local_purchasedtl.objects.select_for_update().filter(
            lp_id=lp_data
        )

        # ── STEP 5 : REVERSE STOCK ──────────────────────
        for dtl in lp_details:

            qty = dtl.lp_rec_qty or 0

            # ledger e ei line er joto (+) posted ache, shudhu tototai (-) hobe; 2nd request e 0
            sync_line(dtl.item_id, lp_data.store_id, 0,
                      source_type='LP', source_id=lp_data.lp_id, source_line=dtl.lp_dtl_id,
                      action='UNAPPROVE', legacy_qty=(float(qty) if dtl.is_approved else 0),
                      user=request.user)

        # ── STEP 6 : UPDATE HEADER ──────────────────────
        lp_data.is_approved = False
        lp_data.is_approved_by = None
        lp_data.approved_date = None

        lp_data.save(update_fields=[
            'is_approved',
            'is_approved_by',
            'approved_date'
        ])

        # ── STEP 7 : UPDATE DETAILS ─────────────────────
        lp_details.update(
            is_approved=False,
            approved_date=None
        )

        # ── STEP 8 : UPDATE STOCK LISTS ─────────────────
        stock_lists.objects.filter(
            lp_id=lp_data
        ).update(
            is_approved=False,
            approved_date=None
        )

        return JsonResponse({
            'success': True,
            'msg': 'Local Purchase Unapproved Successfully'
        })

    except local_purchase.DoesNotExist:

        return JsonResponse({
            'success': False,
            'errmsg': 'Local Purchase not found'
        })

    except Exception as e:

        transaction.set_rollback(True)

        return JsonResponse({
            'success': False,
            'errmsg': str(e)
        })
        

@login_required()
def getLocalPurchaseListAPI(request):
    user = request.user
    
    pol_option = request.GET.get('pol_option')
    org_id_wise_filter = request.GET.get('filter_org', '')
    branch_id_wise_filter = request.GET.get('filter_branch', '')
    po_start = request.GET.get('op_start')
    po_end = request.GET.get('op_end')

    filter_kwargs = Q()  # Initialize an empty Q object
    
    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='LPDELBTNACCESS',
        is_active=True
    ).exists()
    
    
    unapproved_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='LPUNAPPRVDBTNACCESS',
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
    lp_data = local_purchase.objects.filter(filter_kwargs)

    # Prepare response data
    data = []
    for lp_list in lp_data:
        org_name = lp_list.id_org.org_name if lp_list.id_org else None
        branch_name = lp_list.branch_id.branch_name if lp_list.branch_id else None
        store_name = lp_list.store_id.store_name if lp_list.store_id else None
        is_approved_by_first = lp_list.is_approved_by.first_name if lp_list.is_approved_by else ""
        is_approved_by_last = lp_list.is_approved_by.last_name if lp_list.is_approved_by else ""
        data.append({
            'lp_id': lp_list.lp_id,
            'lp_no': lp_list.lp_no,
            'clients_name': lp_list.reg_id.full_name if lp_list.reg_id else lp_list.cus_clients_name,
            'mobile_number': lp_list.reg_id.mobile_number if lp_list.reg_id else lp_list.cus_mobile_number,
            'transaction_date': lp_list.transaction_date,
            'approved_date': lp_list.approved_date,
            'org_name': org_name,
            'branch_name': branch_name,
            'store_name': store_name,
            'invoice_no': lp_list.invoice_no,
            'invoice_date': lp_list.invoice_date,
            'is_approved': lp_list.is_approved,
            'is_approved_by_first': is_approved_by_first,
            'is_approved_by_last': is_approved_by_last,
            'has_delete_access': has_access,
            'has_unapproved_access': unapproved_access,
        })

    return JsonResponse({'data': data})

# receive stock local purchase form
@login_required()
def receiveStockLocalPurchaseManagerAPI(request):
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

    # ================================================ approve Btn
    # Check if the user has access to the feature with feature_page_link='LPAPPRACCSS'
    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='LPAPPRACCSS',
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

    return render(request, 'local_purchase/add_local_purchase.html', context)


# edit/update Local Purchase
@login_required()
def editUpdateLocalPurchaseManagerAPI(request, lp_id=None):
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

    # ================================================ approve Btn
    # Check if the user has access to the feature with feature_page_link='LPAPPRACCSS'
    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='LPAPPRACCSS',
        is_active=True
    ).exists()
    
    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()
    
    # Get all active items
    item_data = items.objects.filter(is_active=True).all()

    lp_Data = local_purchase.objects.get(pk=lp_id) if lp_id else None

    # Query local_purchasedtl records related to the lpdtl_data
    lpdtl_data = local_purchasedtl.objects.filter(lp_id=lp_Data).all()

    item_with_lpDtls = []

    for item in item_data:
        store_instance = lp_Data.store_id_id if lp_Data else None
        org_instance = lp_Data.id_org_id if lp_Data else None
        
        # Find the associated lpdtl_data for this item
        lp_dtls = None
        item_instance = None
        available_qty = None
                
        for dtls in lpdtl_data:
            if dtls.item_id == item:
                lp_dtls = dtls
                item_instance = items.objects.get(item_id=dtls.item_id.item_id)
                available_qty = get_available_qty(
                    item_id=item_instance,
                    store_id=store_instance,
                    org_id=org_instance
                )
                break
        if lp_dtls:
            item_with_lpDtls.append({
                'grandQty': available_qty,
                'lp_dtls': lp_dtls,
            })
            
    context = {
        'org_list': org_list,
        'item_with_lpDtls': item_with_lpDtls,
        'lp_Data': lp_Data,
        'has_access': has_access,
        'billingBtn_access': billingBtn_access,
    }

    return render(request, 'local_purchase/edit_local_purchase.html', context)


# Approval Local Purchase
@login_required()
def approvalLocalPurchaseManagerAPI(request, lp_id=None):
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
    
    # Get all active items
    item_data = items.objects.filter(is_active=True).all()

    lp_Data = local_purchase.objects.get(pk=lp_id) if lp_id else None

    # Query local_purchasedtl records related to the lpdtl_data
    lpdtl_data = local_purchasedtl.objects.filter(lp_id=lp_Data).all()

    item_with_lpDtls = []

    for item in item_data:
        store_instance = lp_Data.store_id if lp_Data else None
        org_instance = lp_Data.id_org if lp_Data else None
        
        available_qty = get_available_qty(item_id=item, store_id=store_instance, org_id=org_instance)
        
        # Find the associated lpdtl_data for this item
        lp_dtls = None
        for dtls in lpdtl_data:
            if dtls.item_id == item:
                lp_dtls = dtls
                break
        if lp_dtls:
            item_with_lpDtls.append({
                'grandQty': available_qty,
                'lp_dtls': lp_dtls,
            })

    context = {
        'org_list': org_list,
        'item_with_lpDtls': item_with_lpDtls,
        'lp_Data': lp_Data,
        'billingBtn_access': billingBtn_access,
    }

    return render(request, 'local_purchase/local_purchase_app/approval_local_purchase.html', context)


@login_required()
@block_double_submit()   # double click e 2 ta document (2x stock) hobe na
def receiveLocalPurchaseStockAPI(request):
    resp = {'status': 'failed', 'errmsg': 'Failed ...'}
    data = request.POST

    id_org = data.get("org")
    branch_id = data.get("branchs")
    store_id =data.get("current_store")
    reg_id = data.get("reg_id")
    if reg_id == '' or reg_id is None:
        reg_id = None  # Handle empty or missing reg_id
    is_approved_by_user = data.get('is_approved_by_user_id')
    is_credit = int(data.get('is_credit', 0))
    is_cash = int(data.get('is_cash', 0))

    item_ids = data.getlist('item_id[]')
    item_qtys = data.getlist('item_qty[]')
    item_prices = data.getlist('item_price[]')
    dis_percentages = data.getlist('dis_percentage[]')
    item_batchs = data.getlist('item_batchs[]')
    item_exp_dates = data.getlist('item_exp_dates[]')
    is_approved = int(data.get('is_approved', 0))

    clients_name = data['clients_name']
    cus_mobile_number = data['cus_mobile_number']
    cus_gender = data.get('cus_gender', None)
    cus_emrg_person = data['cus_emrg_person']
    cus_emrg_mobile = data['cus_emrg_mobile']
    cus_address = data['cus_address']
    
    # Handle invoice_no and invoice_date with fallback to None
    invoice_no = data.get('invoice_no') or None
    invoice_date = data.get('invoice_date') or None
    if invoice_date == '':
        invoice_date = None  # Set empty string to None

    store_instance = store.objects.get(store_id=store_id)
    
    org_instance = organizationlst.objects.get(org_id=id_org)
    branch_instance = branchslist.objects.get(branch_id=branch_id)

    # Auto Batch No: blank / preview (TBB-...) box gets a reserved unique number, typed batch is kept
    item_batchs = fill_auto_batches(item_batchs, item_ids, [store_id] * len(item_ids))
    
    # Create a list to store error messages for existing items
    existing_items_err_msgs = []

    if org_instance.is_grn_without_batch == False:
        for item_id, item_batch_value in zip(item_ids, item_batchs):
            # Fetch the item associated with the item_id
            item_instance = items.objects.get(item_id=item_id, org_id=id_org)

            # Check if an item with the same item_id exists in opening_stockdtl
            if local_purchasedtl.objects.filter(Q(item_id=item_instance) & Q(store_id=store_instance) & Q(item_batch__iexact=item_batch_value)).exists():
                errmsg = f"This Item: '{item_instance.item_name}' is already exists in this Batch No: '{item_batch_value}' and Store: '{store_instance.store_name}' Please.. Change the 'Batch No' ..."
                existing_items_err_msgs.append(errmsg)

        # Check if there are any existing items
        if existing_items_err_msgs:
            # If there are existing items, return an error response
            return JsonResponse({'success': False, 'errmsg': ', '.join(existing_items_err_msgs)})
    else:
        resp['status'] = 'success'

    try:
        with transaction.atomic():
            try:
                user_instance = None
                if is_approved_by_user:
                    user_instance = User.objects.get(user_id=is_approved_by_user)
            except User.DoesNotExist:
                return JsonResponse({'errmsg': 'User with the provided ID does not exist.'}, status=400)

            reg_instance = None
            if reg_id:
                try:
                    reg_instance = in_registrations.objects.get(reg_id=reg_id)
                except in_registrations.DoesNotExist:
                    reg_instance = None  # Set reg_instance to None if not found

            receiveLP = local_purchase(
                id_org=org_instance,
                branch_id=branch_instance,
                reg_id=reg_instance,  # Save reg_instance as None if not found
                is_cash=is_cash,
                is_credit=is_credit,
                store_id=store_instance,
                transaction_date=data['transaction_date'],
                invoice_no=invoice_no,
                invoice_date=invoice_date,
                cus_clients_name=clients_name,
                cus_mobile_number=cus_mobile_number,
                cus_gender=cus_gender,
                cus_emrg_person=cus_emrg_person,
                cus_emrg_mobile=cus_emrg_mobile,
                cus_address=cus_address,
                is_approved=is_approved,
                is_approved_by=user_instance,
                approved_date=data['approved_date'],
                remarks=data['remarks'],
                ss_creator=request.user
            )
            receiveLP.save()

            for item_id, qty, item_price, dis_percentage, batch, exp_dates in zip(item_ids, item_qtys, item_prices, dis_percentages, item_batchs, item_exp_dates):
                item_instance = items.objects.get(item_id=item_id)

                # Handle null or empty expiration dates
                if exp_dates in [None, '']:
                    exp_dates = None  # Set to None for empty values

                rec_qty = float(qty)
                rec_dis_perc = float(dis_percentage)

                receiveLPDtl = local_purchasedtl(
                    lp_rec_qty=rec_qty,
                    unit_price=item_price,
                    dis_percentage=rec_dis_perc,
                    item_batch=batch,
                    item_exp_date=exp_dates,
                    item_id=item_instance,
                    lp_id=receiveLP,
                    store_id=store_instance,
                    reg_id=reg_instance,  # Save reg_instance as None if not found
                    lp_rec_date=receiveLP.transaction_date,
                    is_approved=receiveLP.is_approved,
                    approved_date=receiveLP.approved_date,
                    ss_creator=request.user
                )
                receiveLPDtl.save()

                stock_data = stock_lists(
                    lp_id=receiveLP,
                    lp_dtl_id=receiveLPDtl,
                    stock_qty=rec_qty,
                    item_batch=batch,
                    item_exp_date=exp_dates,
                    item_id=item_instance,
                    store_id=store_instance,
                    recon_type=True, #recon_type=True is adding item in stock list
                    is_approved=receiveLP.is_approved,
                    approved_date=receiveLP.approved_date,
                    ss_creator=request.user
                )
                stock_data.save()

                if (is_cash == 1 and is_approved == 1):
                    # Get or create the cash_on_hands record
                    cashOnHands, created = cash_on_hands.objects.get_or_create(
                        org_id=org_instance,
                        branch_id=branch_instance,
                        defaults={'on_hand_cash': 0}  # Initialize to 0 if a new record is created
                    )

                    lp_qty = float(qty)
                    lp_price = float(item_price)
                    lp_discount = float(dis_percentage)

                    # Calculate total amount, discount, and final amount for the current item
                    lp_totalamt = lp_qty * lp_price
                    total_lp_dis_per = lp_discount / 100
                    total_dis_amt = lp_totalamt * total_lp_dis_per

                    # Calculate the final amount for this transaction
                    final_amt = lp_totalamt - total_dis_amt

                    # Update on_hand_cash by subtracting the final amount for this transaction
                    cashOnHands.on_hand_cash = F('on_hand_cash') - final_amt

                    # Save the updated cashOnHands and refresh from the database
                    cashOnHands.save()
                    cashOnHands.refresh_from_db()

                # Check if item and store combination exists in in_stock
                approved_status = receiveLP.is_approved
                        
                if approved_status:
                    sync_line(item_instance, store_instance, float(rec_qty or 0),
                              source_type='LP', source_id=receiveLP.lp_id, source_line=receiveLPDtl.lp_dtl_id,
                              action='APPROVE', user=request.user)
                    # in_stock_obj, created = in_stock.objects.get_or_create(
                    #     item_id=item_instance,
                    #     store_id=store_instance,
                    #     defaults={
                    #         'stock_qty': rec_qty,
                    #     }
                    # )
                    # if not created:
                    #     # If the record exists, update the stock_qty
                    #     in_stock_obj.stock_qty += rec_qty
                    #     in_stock_obj.save()

            # Update notification JSON after invoice save
            save_notification_data_json()
                    
            resp['status'] = 'success'
            return JsonResponse({'success': True, 'msg': 'Successful'})

    except organizationlst.DoesNotExist:
        resp['errmsg'] = 'Organization associated with the user does not exist.'
    except branchslist.DoesNotExist:
        resp['errmsg'] = 'Branch associated with the user does not exist.'
    except in_registrations.DoesNotExist:
        resp['errmsg'] = 'Registrations Client Not Found... Please Choose First!..'
    except IntegrityError as e:
        print(f"Integrity error occurred: {str(e)}")
        resp['errmsg'] = 'Database integrity error occurred. Please check your input.'
    except Exception as e:
        print(f"General error occurred: {str(e)}")
        resp['errmsg'] = f"Error: {str(e)}"

    return JsonResponse(resp)


@login_required()
def updateLocalPurchaseManagerAPI(request):
    resp = {'success': False, 'errmsg': 'Fails'}
    data = request.POST

    lp_id = data.get('lp_id')

    if lp_id.isnumeric() and int(lp_id) > 0:
        id_org = data.get("org")
        branch_id = data.get("branchs")
        store_id = data.get("current_store")
        reg_id = data.get("reg_id")
        if reg_id == '' or reg_id is None:
            reg_id = None  # Handle empty or missing reg_id
        is_approved_by_user = data.get('is_approved_by_user_id')
        is_credit = int(data.get('is_credit', 0))
        is_cash = int(data.get('is_cash', 0))

        item_ids = data.getlist('item_id[]')
        item_qtys = data.getlist('item_qty[]')
        item_prices = data.getlist('item_price[]')
        dis_percentages = data.getlist('dis_percentage[]')
        item_batchs = data.getlist('item_batchs[]')
        item_exp_dates = data.getlist('item_exp_dates[]')
        is_approved = int(data.get('is_approved', 0))

        clients_name = data['clients_name']
        cus_mobile_number = data['cus_mobile_number']
        cus_gender = data.get('cus_gender', None)
        cus_emrg_person = data['cus_emrg_person']
        cus_emrg_mobile = data['cus_emrg_mobile']
        cus_address = data['cus_address']

        # Handle invoice_no and invoice_date with fallback to None
        invoice_no = data.get('invoice_no') or None
        invoice_date = data.get('invoice_date') or None
        if invoice_date == '':
            invoice_date = None  # Set empty string to None

        try:
            # Check if the user exists
            user_instance = None
            if is_approved_by_user:
                user_instance = User.objects.get(user_id=is_approved_by_user)
        except User.DoesNotExist:
            return JsonResponse({'errmsg': 'User with the provided ID does not exist.'}, status=400)

        try:
            store_instance = store.objects.get(store_id=store_id)
            org_instance = organizationlst.objects.get(org_id=id_org)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            lpreceivestock = local_purchase.objects.get(lp_id=lp_id)

            reg_instance = None
            if reg_id:
                try:
                    reg_instance = in_registrations.objects.get(reg_id=reg_id)
                except in_registrations.DoesNotExist:
                    reg_instance = None  # Set reg_instance to None if not found

            # Auto Batch No: lines already saved in this LP keep their batch; new blank / TBB-... rows get a new number
            if not lpreceivestock.is_approved:
                existing_batches = {
                    (str(i), str(st or ''), (b or '').strip().lower())
                    for i, st, b in local_purchasedtl.objects.filter(lp_id=lpreceivestock)
                                                             .values_list('item_id', 'store_id', 'item_batch')
                }
                item_batchs = fill_auto_batches(item_batchs, item_ids, [store_id] * len(item_ids), existing=existing_batches)

            if org_instance.is_grn_without_batch == False:
                for item_id, item_batch_value in zip(item_ids, item_batchs):
                    # Fetch the item associated with the item_id
                    item_value = items.objects.get(item_id=item_id, org_id=id_org)

                    # Check if the same combination of item_id, store_id, and item_batch exists in local_purchasedtl for another lp_id
                    existing_items = local_purchasedtl.objects.filter(
                        Q(item_id=item_value) & Q(store_id=store_instance) & Q(item_batch__iexact=item_batch_value)
                    ).exclude(lp_id=lpreceivestock)

                    if existing_items.exists():
                        errmsg = f"This Item: '{item_value.item_name}' is already exists in this Batch No: '{item_batch_value}' and Store: '{store_instance.store_name}' Plz Change the Batch No..."
                        return JsonResponse({'success': False, 'errmsg': errmsg})
            else:
                resp['status'] = 'success'

            # If it's already approved
            if lpreceivestock.is_approved:
                return JsonResponse({'success': False, 'errmsg': 'Already Approved!'})

            try:
                with transaction.atomic():
                    # Lock + approve check inside the transaction (double click / 2 jon eki shathe approve)
                    lpreceivestock = local_purchase.objects.select_for_update().get(lp_id=lpreceivestock.lp_id)
                    if lpreceivestock.is_approved:
                        return JsonResponse({'success': False, 'errmsg': 'Already Approved!'})
                    # Update the local_purchase instance
                    lpreceivestock.store_id = store_instance
                    lpreceivestock.id_org = org_instance
                    lpreceivestock.branch_id = branch_instance
                    lpreceivestock.reg_id = reg_instance
                    lpreceivestock.transaction_date = data.get('transaction_date')
                    lpreceivestock.invoice_no = invoice_no
                    lpreceivestock.invoice_date = invoice_date
                    lpreceivestock.is_approved = is_approved
                    lpreceivestock.is_approved_by = user_instance
                    lpreceivestock.approved_date = data.get('approved_date')
                    lpreceivestock.remarks = data.get('remarks') or ''
                    lpreceivestock.is_credit = is_credit
                    lpreceivestock.is_cash = is_cash
                    lpreceivestock.cus_clients_name = clients_name
                    lpreceivestock.cus_mobile_number = cus_mobile_number
                    lpreceivestock.cus_gender = cus_gender
                    lpreceivestock.cus_emrg_person = cus_emrg_person
                    lpreceivestock.cus_emrg_mobile = cus_emrg_mobile
                    lpreceivestock.cus_address = cus_address
                    lpreceivestock.ss_modifier = request.user
                    lpreceivestock.save()

                    # Update or create local_purchasedtl instances for each item
                    for item_id, item_price, qty, batch, exp_dates, dis_perc in zip(item_ids, item_prices, item_qtys, item_batchs, item_exp_dates, dis_percentages):
                        item_instance = items.objects.get(item_id=item_id)

                        # --- FIX: compute numeric values ONCE, unconditionally,
                        # so they are always defined regardless of is_cash/is_approved ---
                        lp_qty = float(qty)
                        lp_price = float(item_price)
                        lp_discount = float(dis_perc) if dis_perc not in (None, '') else 0.0

                        lpreceivestockDtl, created = local_purchasedtl.objects.update_or_create(
                            lp_id=lpreceivestock,
                            item_id=item_instance,
                            defaults={
                                'lp_rec_qty': qty,
                                'item_batch': batch,
                                'item_exp_date': exp_dates or None,  # Handle empty string for item_exp_date
                                'store_id': store_instance,
                                'unit_price': item_price,
                                'dis_percentage': dis_perc,
                                'lp_rec_date': lpreceivestock.transaction_date,
                                'is_approved': lpreceivestock.is_approved,
                                'approved_date': lpreceivestock.approved_date,
                                'ss_modifier': request.user,
                            }
                        )

                        # Save the local_purchasedtl instance
                        lpreceivestockDtl.save()

                        # Update or create stock_lists
                        stock_data, created = stock_lists.objects.update_or_create(
                            lp_id=lpreceivestock,
                            lp_dtl_id=lpreceivestockDtl,
                            item_id=item_instance,
                            defaults={
                                'stock_qty': qty,
                                'item_batch': batch,
                                'item_exp_date': exp_dates or None,  # Handle empty string for item_exp_date
                                'store_id': store_instance,
                                'recon_type': True,  # recon_type=True is adding item in stock list
                                'is_approved': lpreceivestock.is_approved,
                                'approved_date': lpreceivestock.approved_date,
                                'ss_modifier': request.user
                            }
                        )

                        # Save the stock_lists instance
                        stock_data.save()

                        if (is_cash == 1 and is_approved == 1):
                            # Get or create the cash_on_hands record
                            cashOnHands, created = cash_on_hands.objects.get_or_create(
                                org_id=org_instance,
                                branch_id=branch_instance,
                                defaults={'on_hand_cash': 0}  # Initialize to 0 if a new record is created
                            )

                            # Calculate total amount, discount, and final amount for the current item
                            lp_totalamt = lp_qty * lp_price
                            total_lp_dis_per = lp_discount / 100
                            total_dis_amt = lp_totalamt * total_lp_dis_per

                            # Calculate the final amount for this transaction
                            final_amt = lp_totalamt - total_dis_amt

                            # Update on_hand_cash by subtracting the final amount for this transaction
                            cashOnHands.on_hand_cash = F('on_hand_cash') - final_amt

                            # Save the updated cashOnHands and refresh from the database
                            cashOnHands.save()
                            cashOnHands.refresh_from_db()

                        # Check if item and store combination exists in in_stock
                        approved_status = lpreceivestockDtl.is_approved

                        if approved_status:
                            sync_line(item_instance, store_instance, float(lp_qty or 0),
                                      source_type='LP', source_id=lpreceivestock.lp_id, source_line=lpreceivestockDtl.lp_dtl_id,
                                      action='APPROVE', user=request.user)

                    # Update notification JSON after invoice save
                    save_notification_data_json()

                    resp['success'] = True
                    return JsonResponse({'success': True, 'msg': 'Successful'})
            except User.DoesNotExist:
                return JsonResponse({'errmsg': 'Transjection not submit.'}, status=400)
        except Exception as e:
            print("Error:", str(e))
            resp['errmsg'] = str(e)

    return HttpResponse(json.dumps(resp), content_type="application/json")



@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def deleteLocalPurchaseDetails(request, lp_dtl_id):
    if request.method == 'DELETE':
        try:
            # Get the lP_dtl instance using lp_dtl_id
            lP_dtl = local_purchasedtl.objects.get(lp_dtl_id=lp_dtl_id)
            # approved line delete korle stock e (+) theke jeto -> block
            if lP_dtl.is_approved or (lP_dtl.lp_id and lP_dtl.lp_id.is_approved):
                return JsonResponse({'success': False, 'errmsg': 'Approved local purchase item delete kora jabe na. Age Unapprove korun.'})

            # Delete records related to the specified lP_dtl
            # Make sure to use the correct model relationships
            stock_data = stock_lists.objects.filter(lp_dtl_id=lp_dtl_id)
            stock_data.delete()
            lP_dtl.delete()

            # Update notification JSON after invoice save
            save_notification_data_json()
            
            return JsonResponse({'success': True, 'msg': f'Successfully deleted'})
        except local_purchasedtl.DoesNotExist:
            return JsonResponse({'success': False, 'errmsg': f'lp_dtl_id {lp_dtl_id} not found.'})
    return JsonResponse({'success': False, 'errmsg': 'Invalid request method.'})


# Report Local Purchase
@login_required()
def localPurchaseReportManagerAPI(request, lp_id=None):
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

    lp_Data = local_purchase.objects.get(pk=lp_id) if lp_id else None

    # Query without_GRNdtl records related to the withgrnData
    lpdtl_data = local_purchasedtl.objects.filter(lp_id=lp_Data).all()

    item_with_lpDtls = []

    for item in item_data:
        store_instance = lp_Data.store_id_id if lp_Data else None
        org_instance = lp_Data.id_org_id if lp_Data else None
        
        # Find the associated grn_dtls for this item
        lp_dtls = None
        item_instance = None
        available_qty = None
        
        for dtls in lpdtl_data:
            if dtls.item_id == item:
                lp_dtls = dtls
                item_instance = items.objects.get(item_id=dtls.item_id.item_id)
                available_qty = get_available_qty(
                    item_id=item_instance,
                    store_id=store_instance,
                    org_id=org_instance
                )
                break
        if lp_dtls:
            item_with_lpDtls.append({
                'grandQty': available_qty,
                'lp_dtls': lp_dtls,
            })

    context = {
        'org_list': org_list,
        'item_with_lpDtls': item_with_lpDtls,
        'lp_Data': lp_Data,
    }

    return render(request, 'local_purchase/lp_report.html', context)

# ================================ lp details report ==================================
# get clients transaction Details
@login_required()
def localPurchaseDetailsReportsAPI(request):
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

            local_purchases = local_purchase.objects.filter(id_org=org_id, is_approved=True, transaction_date__range=(start_date, end_date))
            if not local_purchases.exists():
                return JsonResponse({'message': 'No local purchases found for this organization.'}, status=200)

            data = []
            for lp_data in local_purchases:
                pur_details = []
                grand_lp_total = 0
                branch_name = lp_data.branch_id.branch_name

                lp_details = local_purchasedtl.objects.filter(lp_id=lp_data)

                for lpdetail in lp_details:
                    total_amount = lpdetail.unit_price * lpdetail.lp_rec_qty
                    dis_percent = lpdetail.dis_percentage or 0
                    total_dis_amt = total_amount * (dis_percent / 100)
                    row_total_amount = total_amount - total_dis_amt
                    grand_lp_total += row_total_amount

                    pur_details.append({
                        'item_id': lpdetail.item_id.item_id,
                        'item_name': lpdetail.item_id.item_name,
                        'uom': lpdetail.item_id.item_uom_id.item_uom_name,
                        'sales_rate': lpdetail.unit_price,
                        'qty': lpdetail.lp_rec_qty,
                        'dis_perc': dis_percent,
                    })

                # if lp_data.is_credit and grand_lp_total > 0:
                data.append({
                    'trans_id': lp_data.lp_id,
                    'trans_no': lp_data.lp_no,
                    'clients_name': lp_data.reg_id.full_name if lp_data.reg_id else lp_data.cus_clients_name,
                    'clients_phone': lp_data.reg_id.mobile_number if lp_data.reg_id else lp_data.cus_mobile_number,
                    'trans_date': lp_data.transaction_date,
                    'branch': branch_name,
                    'trns_amt': grand_lp_total,
                    'details_data': pur_details,
                })

            data = sorted(data, key=lambda x: x['trans_date'], reverse=True)
            return JsonResponse(data, safe=False)

        return JsonResponse({'error': 'Invalid request'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)