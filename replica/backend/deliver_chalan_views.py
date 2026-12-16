
import sys
import json
import traceback
from collections import defaultdict
from num2words import num2words
from pickle import FALSE
from datetime import datetime
from django.db.models import Q, Sum, F, ExpressionWrapper, FloatField
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.decorators import login_required
from django.core.serializers import serialize
from django.utils.dateparse import parse_date
from django.utils import timezone
from sqlalchemy import true
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from item_pos.invoice_no import resolve_invoice_pk
from item_pos.models import invoice_pasting_dtl, pasting_delivery_dtl
from item_pos.pasting import (consume_on_delivery, read_store_choices, restore_on_delete,
                              store_options, pasting_rows_for_chalan, is_pasting_row,
                              components_for_page, delivered_components, delivered_stores_of)
from organizations.models import branchslist, organizationlst
from item_setup.models import items
from stock_list.stock_qty import get_available_qty
from store_setup.models import store
from stock_list.models import in_stock
from stock_list.stock_service import sync_line
from stock_list.submit_guard import block_double_submit
from select_bill_receipt.models import in_bill_receipts
from select_bill_receipt import layouts as receipt_layouts
from drivers_setup.models import drivers_list
from registrations.models import in_registrations
from user_auth.utils.notification_data_context import save_notification_data_json
from user_setup.models import access_list
from deliver_chalan.models import delivery_Chalan_list, delivery_Chalandtl_list, manual_delivery_info
from replica.backend.item_pick import pick_invoice_item, pick_chalan_row, pick_chalan_rows
from replica.backend.display_caps import cap_buyer_rows
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def deliveryChalanManagerAPI(request):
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
    
    apppenlistbtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='APPROPENLISTBTNACC',
        is_active=True
    ).exists()
    
    context = {
        'org_list': org_list,
        'billingBtn_access': billingBtn_access,
        'apppenlistbtn_access': apppenlistbtn_access,
    }

    return render(request, 'deliver_chalan/deliver_chalan_list.html', context)


@login_required()
def pendingApprovalManualChalanAPI(request):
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

    return render(request, 'deliver_chalan/manual_chalan_unapprove_list.html', context)


# pending invoice list
@login_required()
def fetchDeliveryChalanPendingDataAPI(request):
    # Extract filter parameters from the request
    filter_org = request.GET.get('filter_org')
    filter_branch = request.GET.get('filter_branch')
    start_form = request.GET.get('start_form')
    end_to = request.GET.get('end_to')

    # Convert date strings to datetime objects
    start_date = parse_date(start_form)
    end_date = parse_date(end_to)

    # Filter the invoice_list queryset based on the selected filters
    inv_list = invoice_list.objects.all()

    if filter_org:
        inv_list = inv_list.filter(org_id=filter_org)
    if filter_branch:
        inv_list = inv_list.filter(branch_id=filter_branch)
    if start_date:
        inv_list = inv_list.filter(invoice_date__gte=start_date)
    if end_date:
        inv_list = inv_list.filter(invoice_date__lte=end_date)

    # Serialize the queryset to JSON format
    data = []
    for invs in inv_list:

        # Calculate total_qty = Sum(qty - is_cancel_qty)
        # item-return rows are not delivered: the chalan is for the sold items only
        inv_dtls = invoicedtl_list.objects.filter(inv_id=invs, is_return=False).annotate(
            effective_qty=ExpressionWrapper(F('qty') - F('is_cancel_qty'), output_field=FloatField())
        )
        total_qty = inv_dtls.aggregate(totalQty=Sum('effective_qty'))['totalQty'] or 0

        # Calculate delivered_qty = Sum(deliver_qty - is_cancel_qty)
        chalan_dtls = delivery_Chalandtl_list.objects.filter(inv_id=invs).annotate(
            effective_deliver_qty=ExpressionWrapper(F('deliver_qty') - F('is_cancel_qty'), output_field=FloatField())
        )
        delivered_qty = chalan_dtls.aggregate(deliveredQty=Sum('effective_deliver_qty'))['deliveredQty'] or 0

        pending_qty = total_qty - delivered_qty

        if total_qty > delivered_qty:
            invs_data = {
                'inv_id': invs.inv_id if invs.inv_id else '',
                'inv_no': invs.inv_no or invs.inv_id,
                'invoice_date': invs.invoice_date,
                'customer_name': invs.reg_id.full_name if invs.reg_id and invs.reg_id.reg_id else invs.customer_name,
                'mobile': invs.reg_id.mobile_number if invs.reg_id and invs.reg_id.reg_id else invs.mobile_number,
                'address': invs.reg_id.address if invs.reg_id and invs.reg_id.reg_id else invs.address,
                'ss_creator': invs.ss_creator.username,
                'is_modified': invs.is_modified_item,
                'total_qty': total_qty,
                'delivered_qty': delivered_qty,
                'pending_qty': pending_qty,
            }

            data.append(invs_data)

    return JsonResponse({'data': data})


# delivered lists
@login_required()
def fetchDeliveryChalanDataAPI(request):
    user = request.user
    # Extract filter parameters from the request
    filter_org = request.GET.get('filter_org')
    filter_branch = request.GET.get('filter_branch')
    start_form = request.GET.get('start_form')
    end_to = request.GET.get('end_to')

    # Convert date strings to datetime objects
    start_date = parse_date(start_form)
    end_date = parse_date(end_to)
    
    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='MANUALCHALANUNAPPACCBTN',
        is_active=True
    ).exists()

    # Filter the delivery_Chalan_list queryset based on the selected filters
    chalans = delivery_Chalan_list.objects.all()

    if filter_org:
        chalans = chalans.filter(org_id=filter_org)
    if filter_branch:
        chalans = chalans.filter(branch_id=filter_branch)
    if start_date:
        chalans = chalans.filter(create_date__gte=start_date)
    if end_date:
        chalans = chalans.filter(create_date__lte=end_date)

    # Prefetch related manual_delivery_info data to minimize database queries
    chalans = chalans.prefetch_related(
        Prefetch(
            'chalan_id2mdeli_info',
            queryset=manual_delivery_info.objects.all(),
            to_attr='manual_info'
        )
    )

    # Serialize the queryset to JSON format
    data = []
    for chalan in chalans:
        chalan_dtl_list = []
        for infoDtl in getattr(chalan, 'manual_info', []):
            chalan_dtl = {
                "customer_name": infoDtl.customer_name,
                "mobile_no": infoDtl.mobile_number,
                "address": infoDtl.address,
            }
            chalan_dtl_list.append(chalan_dtl)

        # Handle cases where customer_name, mobile, or address are empty
        customer_name = chalan.inv_id.customer_name if chalan.inv_id and chalan.inv_id.customer_name else ""
        mobile = chalan.inv_id.mobile_number if chalan.inv_id and chalan.inv_id.mobile_number else ""
        address = chalan.inv_id.address if chalan.inv_id and chalan.inv_id.address else ""

        if not customer_name and chalan_dtl_list:
            customer_name = chalan_dtl_list[0].get("customer_name", "")
        if not mobile and chalan_dtl_list:
            mobile = chalan_dtl_list[0].get("mobile_no", "")
        if not address and chalan_dtl_list:
            address = chalan_dtl_list[0].get("address", "")

        chalan_data = {
            'inv_id': chalan.inv_id.inv_id if chalan.inv_id else '',
            'chalan_id': chalan.chalan_id,
            'create_date': chalan.create_date,
            'invoice_no': (chalan.inv_id.inv_no or chalan.inv_id.inv_id) if chalan.inv_id else '',
            'chalan_no': chalan.chalan_id,
            'customer_name': customer_name,
            'mobile': mobile,
            'address': address,
            'is_created': chalan.is_created,
            'is_update': chalan.is_update,
            'is_modified': chalan.is_modified_item,
            'is_approved': chalan.is_approved,
            'is_manual_chalan': chalan.is_manual_chalan,
            'is_out_sourceing': chalan.is_out_sourceing,
            'is_direct_sales': chalan.is_direct_or_hold,
            'is_hold': chalan.is_direct_or_hold,
            'is_hold_approve': chalan.is_hold_approve,
            'chalans_dtl': chalan_dtl_list,
            'has_access': has_access,
            'has_pasting': pasting_delivery_dtl.objects.filter(chalan_id=chalan).exists(),
        }

        data.append(chalan_data)

    return JsonResponse({'data': data})


@login_required()
def fetchpendingUnApproDeliveryChalanDataAPI(request):
    user = request.user
    filter_org = request.GET.get('filter_org')
    filter_branch = request.GET.get('filter_branch')
    start_form = request.GET.get('start_form')
    end_to = request.GET.get('end_to')

    start_date = parse_date(start_form)
    end_date = parse_date(end_to)

    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='MANUALCHALANUNAPPACCBTN',
        is_active=True
    ).exists()

    chalans = delivery_Chalan_list.objects.filter(is_approved=False, is_manual_chalan=True).all()

    if filter_org:
        chalans = chalans.filter(org_id=filter_org)
    if filter_branch:
        chalans = chalans.filter(branch_id=filter_branch)
    if start_date:
        chalans = chalans.filter(create_date__gte=start_date)
    if end_date:
        chalans = chalans.filter(create_date__lte=end_date)

    chalans = chalans.select_related('branch_id').prefetch_related(
        Prefetch(
            'chalan_id2mdeli_info',
            queryset=manual_delivery_info.objects.all(),
            to_attr='manual_info'
        )
    )

    data = []
    for chalan in chalans:
        chalan_dtl_list = []
        for infoDtl in getattr(chalan, 'manual_info', []):
            chalan_dtl_list.append({
                "customer_name": infoDtl.customer_name,
                "mobile_no": infoDtl.mobile_number,
                "address": infoDtl.address,
            })

        customer_name = chalan.inv_id.customer_name if chalan.inv_id and chalan.inv_id.customer_name else ""
        mobile = chalan.inv_id.mobile_number if chalan.inv_id and chalan.inv_id.mobile_number else ""
        address = chalan.inv_id.address if chalan.inv_id and chalan.inv_id.address else ""

        if not customer_name and chalan_dtl_list:
            customer_name = chalan_dtl_list[0].get("customer_name", "")
        if not mobile and chalan_dtl_list:
            mobile = chalan_dtl_list[0].get("mobile_no", "")
        if not address and chalan_dtl_list:
            address = chalan_dtl_list[0].get("address", "")

        branch_name = chalan.branch_id.branch_name if getattr(chalan, 'branch_id', None) else ""

        chalan_data = {
            'inv_id': chalan.inv_id.inv_id if chalan.inv_id else '',
            'chalan_id': chalan.chalan_id,
            'create_date': chalan.create_date,
            'invoice_no': (chalan.inv_id.inv_no or chalan.inv_id.inv_id) if chalan.inv_id else '',
            'chalan_no': chalan.chalan_id,
            'branch_name': branch_name,
            'customer_name': customer_name,
            'mobile': mobile,
            'address': address,
            'is_created': chalan.is_created,
            'is_update': chalan.is_update,
            'is_modified': chalan.is_modified_item,
            'is_approved': chalan.is_approved,
            'is_manual_chalan': chalan.is_manual_chalan,
            'is_out_sourceing': chalan.is_out_sourceing,
            'is_direct_sales': chalan.is_direct_or_hold,
            'is_hold': chalan.is_direct_or_hold,
            'is_hold_approve': chalan.is_hold_approve,
            'chalans_dtl': chalan_dtl_list,
            'has_access': has_access,
            'has_pasting': pasting_delivery_dtl.objects.filter(chalan_id=chalan).exists(),
        }

        data.append(chalan_data)

    return JsonResponse({'data': data})


# edit/update opening stock
@login_required()
def updateDeliveryChalanAPI(request, inv_id=None):
    user = request.user
    chalan_data = invoice_list.objects.get(inv_id=inv_id)
    
    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()
    
    apppenlistbtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='APPROPENLISTBTNACC',
        is_active=True
    ).exists()

    context = {
        'chalan_data': chalan_data,
        'billingBtn_access': billingBtn_access,
        'apppenlistbtn_access': apppenlistbtn_access,
    }
   
    return render(request, 'deliver_chalan/update_delivery_chalan.html', context)


@login_required()
def getDeliveryChalanDataAPI(request):
    inv_id = resolve_invoice_pk(request.GET.get('inv_id'))  # inv_no or inv_id

    if not inv_id:
        return JsonResponse({'error': 'No Chalan ID provided'}, status=400)

    try:
        # Get Chalan and delivery details
        chalan_data = invoice_list.objects.get(inv_id=inv_id)
        # item-return rows are not delivered: the chalan is for the sold items only
        # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
        picked = pick_invoice_item(inv_id)
        inv_detail_data = [picked] if picked else []

        store_instances = store.objects.filter(org_id=chalan_data.org_id, is_active=True)

        # Prepare main chalan data
        data = {
            'inv_id': chalan_data.inv_id,
            'inv_no': chalan_data.inv_no or str(chalan_data.inv_id),
            'org_id': chalan_data.org_id.org_id if chalan_data.org_id else '',
            'org_name': chalan_data.org_id.org_name if chalan_data.org_id else '',
            'branch_id': chalan_data.branch_id.branch_id if chalan_data.branch_id else '',
            'branch_name': chalan_data.branch_id.branch_name if chalan_data.branch_id else '',
            'store_id': chalan_data.cash_point.store_name if chalan_data.cash_point else '',
            'customer_name': chalan_data.customer_name,
            'road_no': chalan_data.road_no,
            'address': chalan_data.address,
            'gender': chalan_data.gender,
            'mobile_number': chalan_data.mobile_number,
            'area': chalan_data.area,
            'emergency_person': chalan_data.emergency_person,
            'emergency_phone': chalan_data.emergency_phone,
            'house_no': chalan_data.house_no,
            'sector_no': chalan_data.sector_no,
            'driver_id': chalan_data.driver_id.driver_id if chalan_data.driver_id else '',
            'driver_name': chalan_data.driver_name,
            'driver_mobile': chalan_data.driver_mobile,
        }

        chalan_details = []

        # Loop over chalan detail data to prepare the response
        for detail in inv_detail_data:

            stores_with_qty = []
            max_stock_qty = -1
            max_stock_store_id = None


            # Fetch the item to get its default_store
            item_instance = items.objects.filter(item_id=detail.item_id.item_id).first()
            default_store_id = item_instance.default_store.store_id if item_instance and item_instance.default_store else None

            for store_instance in store_instances:
                stock_qty = 0
                in_stock_entry = in_stock.objects.filter(item_id=detail.item_id, store_id=store_instance).first()
                stock_qty = in_stock_entry.stock_qty if in_stock_entry else 0

                if stock_qty > max_stock_qty:
                    max_stock_qty = stock_qty
                    max_stock_store_id = store_instance.store_id

                stores_with_qty.append({
                    'store_id': store_instance.store_id,
                    'store_name': store_instance.store_name,
                    'stock_qty': stock_qty,
                    'selected': False
                })

            # Fix here: use a different variable name to avoid conflict with the model
            for store_dict in stores_with_qty:
                if default_store_id:
                    store_dict['selected'] = store_dict['store_id'] == default_store_id
                elif max_stock_store_id:
                    store_dict['selected'] = store_dict['store_id'] == max_stock_store_id

            # sales qty sob somoy 1 (puro cancel hole 0)
            sales_qty = 1 if (detail.qty - detail.is_cancel_qty) > 1e-9 else 0

            # oi 1st invoice item er delivery row gulo
            delivery_rows = delivery_Chalandtl_list.objects.filter(
                inv_id=inv_id, invdtl_id=detail
            ).order_by('chanaldtl_id')

            # delivered qty sales qty (1) er beshi hobe na; sob row dhora hoy jate dobar delivery na hoy
            delivered = sum(d.deliver_qty for d in delivery_rows)
            total_deliver_qty = 1 if delivered > 0 and sales_qty else 0

            item_modify = detail.inv_id.is_modified_item

            if item_modify:
                item_name = detail.item_name if detail.item_name else ''
            else:
                item_name = detail.item_id.item_name if detail.item_id and detail.item_id.item_name else ''

            # Filter delivery details for the current item
            delivery_chalan_details = [
                {
                    'inv_id': del_detail.inv_id.inv_id,
                    'invdtl_id': del_detail.invdtl_id.invdtl_id,
                    'item_id': del_detail.item_id.item_id,
                    'item_no': del_detail.item_id.item_no,
                    'item_name': del_detail.item_id.item_name,
                    'chanaldtl_id': del_detail.chanaldtl_id,
                    'chalan_id': del_detail.chalan_id.chalan_id,
                    'deliver_qty': 1 if del_detail.deliver_qty > 0 else 0,
                    'deliver_store': delivered_stores_of(del_detail) or (
                        del_detail.deliver_store.store_name if del_detail.deliver_store else ''),
                    'is_out_sourceing': del_detail.is_out_sourceing,
                    'is_direct_or_hold': del_detail.is_direct_or_hold,
                    'is_hold_approve': del_detail.is_hold_approve,
                    'is_extra_item': del_detail.is_extra_item
                }
                for del_detail in delivery_rows[:1]
            ]

            # pasting row: its components and the stores they can leave from
            # (the pasting item is never in a store: only its components leave stock, at delivery)
            row_is_pasting = is_pasting_row(detail)
            pasting_components = []
            pasting_delivered = []
            if row_is_pasting:
                _src, _comps = components_for_page(detail.item_id, detail)
                for c in _comps:
                    comp = items.objects.filter(item_id=c['component_item_id']).first()
                    if comp is None:
                        continue
                    pasting_components.append({
                        'component_item_id': comp.item_id,
                        'item_no': comp.item_no,
                        'item_name': comp.item_name,
                        'qty_per_unit': c['qty_per_unit'],
                        'uom_name': c['uom_name'],
                        'stores': store_options(comp, chalan_data.org_id_id),
                    })
                pasting_delivered = delivered_components(detail)

            # Append the chalan details, including the total deliver_qty for each item
            chalan_details.append({
                'inv_id': detail.inv_id.inv_id,
                'invdtl_id': detail.invdtl_id,
                'item_id': detail.item_id.item_id,
                'item_no': detail.item_id.item_no,
                'item_name': item_name,
                'sales_qty': sales_qty,
                'stores': stores_with_qty,
                'total_deliver_qty': total_deliver_qty,
                'delivery_details': delivery_chalan_details,  # Add delivery details
                'is_pasting': row_is_pasting,
                'pasting_components': pasting_components,
                'pasting_delivered': pasting_delivered,
            })

        # Add chalan details to the response data
        data['chalan_details'] = chalan_details

        return JsonResponse(data)

    except invoice_list.DoesNotExist:
        return JsonResponse({'error': 'Invoice not found'}, status=404)


@login_required()
def getAllStoreForManualDeliveryChalanAPI(request):
    org_id = request.GET.get('org_id', None)
    item_id = request.GET.get('item_id', None)

    default_store_id = None

    if item_id:
        try:
            item_obj = items.objects.select_related('default_store').get(pk=item_id)
            default_store_id = item_obj.default_store.store_id if item_obj.default_store else None
        except items.DoesNotExist:
            pass

    store_data = store.objects.filter(is_active=True)
    if org_id:
        store_data = store_data.filter(org_id=org_id)

    stores_with_qty = []
    max_stock_qty = -1
    max_stock_store_id = None

    for store_instance in store_data:
        stock_qty = 0
        if item_id:
            in_stock_entry = in_stock.objects.filter(item_id=item_id, store_id=store_instance).first()
            if in_stock_entry and in_stock_entry.stock_qty is not None:
                try:
                    stock_qty = int(in_stock_entry.stock_qty)
                except (ValueError, TypeError):
                    stock_qty = 0

        if stock_qty > max_stock_qty:
            max_stock_qty = stock_qty
            max_stock_store_id = store_instance.store_id

        stores_with_qty.append({
            'store_id': store_instance.store_id,
            'store_name': store_instance.store_name,
            'store_no': store_instance.store_no,
            'org_id': store_instance.org_id_id,
            'branch_id': store_instance.branch_id_id,
            'is_active': store_instance.is_active,
            'stock_qty': stock_qty,
            'selected': False
        })

    for store_dict in stores_with_qty:
        if default_store_id:
            store_dict['selected'] = store_dict['store_id'] == default_store_id
        elif max_stock_store_id:
            store_dict['selected'] = store_dict['store_id'] == max_stock_store_id

    return JsonResponse({'store_data': stores_with_qty})

    
@login_required()
@block_double_submit()   # double click e 2 ta document (2x stock) hobe na
def saveandUpdateDeliveryChalanAPI(request):
    resp = {'status': 'failed', 'errmsg': 'Update Failed'}

    if request.method == 'POST':
        data = request.POST
        inv_id = resolve_invoice_pk(data.get('inv_id'))  # inv_no or inv_id
        driver_id = data.get('driver_id')
        driver_name = data.get('driver_name')
        driver_mobile = data.get('driver_mobile')
        deliveryQty = request.POST.getlist('delivery_qty[]')
        chalan_out_sourceing = data.get('chalan_out_sourceing', False)
        chalan_direct_or_hold = data.get('chalan_direct_or_hold', False)
        org_id = data.get('org_id')
        branch_id = data.get('branch_id')
        road_no = data.get('road_no')
        address = data.get('address')
        mobile_number = data.get('mobile_number')
        area = data.get('area')
        emergency_person = data.get('emergency_person')
        emergency_mobile = data.get('emergency_mobile')
        house_no = data.get('house_no')
        sector_no = data.get('sector_no')
        

        try:
            with transaction.atomic():
                # lock the invoice: two tabs / two users delivering the same bill wait here, then see the real pending qty
                inv_instance = invoice_list.objects.select_for_update().get(inv_id=inv_id)
                org_instance = organizationlst.objects.get(org_id=org_id)
                branch_instance = branchslist.objects.get(branch_id=branch_id)

                invoice = get_object_or_404(invoice_list, inv_id=inv_id)
                is_modified = invoice.is_modified_item

                # nothing to deliver (all items already delivered / every qty 0): do not create an empty chalan
                def _qty(v):
                    try:
                        return float(v or 0)
                    except (TypeError, ValueError):
                        return 0.0
                if not any(_qty(q) > 0 for q in request.POST.getlist('delivery_qty[]')):
                    return JsonResponse({
                        'status': 'failed',
                        'success': False,
                        'errmsg': 'Delivery korar moto kono qty nai. Sob item already delivered ba delivery qty 0.'
                    })
                
                for delQty in deliveryQty:
                    # Convert to number for comparison (a blank cloned row counts as 0)
                    delQty = float(delQty or 0)
                    if delQty < 0:
                        return JsonResponse({
                            'success': False,
                            'errmsg': 'Not Allowed! This Invoice is Modified and Delivery Qty is Greater Than Sales Qty. Please Clear delivery Items History First, Then create a new Delivery Chalan.'
                        })
                    
                # Main row + cloned rows of the same item together must not go
                # above the item's pending qty (sales qty - already delivered qty).
                req_item_qty = defaultdict(float)
                for _item_id, _qty in zip(request.POST.getlist('item_id[]'), deliveryQty):
                    _q = float(_qty or 0)
                    if _q > 0:
                        req_item_qty[str(_item_id)] += _q
                if req_item_qty:
                    sold_rows = (invoicedtl_list.objects
                                 .filter(inv_id=inv_instance, is_return=False,
                                         item_id__in=list(req_item_qty.keys()))
                                 .values('item_id', 'qty', 'is_cancel_qty'))
                    sold_by_item = defaultdict(float)
                    for r in sold_rows:
                        sold_by_item[str(r['item_id'])] += float(r['qty'] or 0) - float(r['is_cancel_qty'] or 0)
                    delivered_by_item = defaultdict(float)
                    for r in (delivery_Chalandtl_list.objects
                              .filter(inv_id=inv_instance, item_id__in=list(req_item_qty.keys()))
                              .values('item_id')
                              .annotate(total=Sum('deliver_qty'))):
                        delivered_by_item[str(r['item_id'])] = float(r['total'] or 0)
                    for _item_id, _qty in req_item_qty.items():
                        pending = round(sold_by_item[_item_id] - delivered_by_item[_item_id], 2)
                        if round(_qty, 2) > pending + 0.001:
                            item_obj = items.objects.filter(item_id=_item_id).first()
                            item_label = item_obj.item_name if item_obj else _item_id
                            return JsonResponse({
                                'status': 'failed',
                                'errmsg': f'{item_label}: delivery qty {round(_qty, 2)} is more than pending qty {pending}.'
                            })

                delivery_chalan = delivery_Chalan_list.objects.create(
                    inv_id=inv_instance,
                    org_id=org_instance,
                    branch_id=branch_instance,
                    is_manual_chalan=False,
                    is_out_sourceing=chalan_out_sourceing,
                    is_direct_or_hold=chalan_direct_or_hold,
                    is_created=True,
                    is_update=True,
                    is_modified_item=is_modified,
                    ss_creator=request.user,
                    ss_modifier=request.user,
                )

                # pasting rows: store picked for each component (pasting_store[])
                pasting_stores = read_store_choices(request.POST)
                has_pasting = False

                delivery_data = list(zip(
                    request.POST.getlist('invdtl_id[]'),
                    request.POST.getlist('item_id[]'),
                    request.POST.getlist('store_name[]'),
                    request.POST.getlist('delivery_qty[]'),
                    request.POST.getlist('out_sourceing[]'),
                    request.POST.getlist('hold_sales[]'),
                ))

                for invdtl_id, item_id, store_name, delivery_qty, out_sourceing, hold_sales in delivery_data:
                    item_instance = items.objects.get(item_id=item_id)
                    store_instance = store.objects.get(store_id=store_name)
                    itemdtl_instance = invoicedtl_list.objects.get(invdtl_id=invdtl_id)

                    deli_qty = float(delivery_qty or 0)

                    if deli_qty > 0:
                        delivery_chalanDtl = delivery_Chalandtl_list.objects.create(
                            del_chalan_date=timezone.now(),
                            chalan_id=delivery_chalan,
                            invdtl_id=itemdtl_instance,
                            inv_id=inv_instance,
                            item_id=item_instance,
                            deliver_store=store_instance,
                            deliver_qty=deli_qty,
                            is_out_sourceing=out_sourceing,
                            is_direct_or_hold=hold_sales,
                            is_extra_item=True,  # Corrected is_extra_item save
                            ss_creator=request.user,
                            ss_modifier=request.user,
                        )

                        # pasting row: the pasting item stays out of in_stock, its components leave their stores
                        if consume_on_delivery(delivery_chalan, delivery_chalanDtl, deli_qty, pasting_stores, request.user, org_instance):
                            has_pasting = True
                            # the row shows the store its components left from (not a store of the pasting item)
                            first = pasting_delivery_dtl.objects.filter(chanaldtl_id=delivery_chalanDtl).order_by('pasting_deli_id').first()
                            if first and first.deliver_store_id and first.deliver_store_id != delivery_chalanDtl.deliver_store_id:
                                delivery_Chalandtl_list.objects.filter(pk=delivery_chalanDtl.pk).update(deliver_store=first.deliver_store)
                            continue

                        # delivered qty leaves the store (ledger line = this chalan row)
                        sync_line(item_instance, store_instance, -deli_qty,
                                  source_type='CHALAN', source_id=delivery_chalan.chalan_id,
                                  source_line=delivery_chalanDtl.chanaldtl_id, action='DELIVERY',
                                  user=request.user, org=org_instance)

                # Update invoice_list
                invoice.road_no = road_no
                invoice.address = address
                invoice.mobile_number = mobile_number
                invoice.area = area
                invoice.emergency_person = emergency_person
                invoice.emergency_phone = emergency_mobile
                invoice.house_no = house_no
                invoice.sector_no = sector_no
                # Update invoice_list model if driver information is provided
                if driver_id or driver_name or driver_mobile:
                    driver_instance = None
                    if driver_id:
                        driver_instance = get_object_or_404(drivers_list, driver_id=driver_id)
                    # 
                    invoice.driver_id = driver_instance
                    invoice.driver_name = driver_name if driver_name else invoice.driver_name
                    invoice.driver_mobile = driver_mobile if driver_mobile else invoice.driver_mobile
                
                invoice.save()
                
                
                # Update notification JSON after invoice save
                save_notification_data_json()

            resp['status'] = 'success'
            resp['inv_id'] = inv_id
            resp['chalan_id'] = delivery_chalan.chalan_id
            resp['is_modified'] = is_modified
            resp['has_pasting'] = has_pasting
            resp['msg'] = 'Chalan updated successfully!'
            return JsonResponse(resp)

        except Exception as e:
            print(f"Error: {e}")
            resp['errmsg'] = str(e)

    return JsonResponse(resp)


@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def deleteChalanDetailsItemsWiseAPI(request, invdtl_id):
    try:
        with transaction.atomic():
            # Get all chalan detail rows for this invoice detail
            chalan_dtl_qs = delivery_Chalandtl_list.objects.select_for_update().filter(invdtl_id=invdtl_id)

            if not chalan_dtl_qs.exists():
                return JsonResponse({
                    'success': False,
                    'errmsg': f'No chalan detail found for invoice detail ID {invdtl_id}.'
                })

            chalan_id_ref = set()  # track unique chalan_id values touched

            for chalan_dtl in chalan_dtl_qs:
                delivered_qty = chalan_dtl.deliver_qty or 0
                cancelled_qty = chalan_dtl.is_cancel_qty or 0
                net_qty = delivered_qty - cancelled_qty

                item_instance = chalan_dtl.item_id
                store_instance = chalan_dtl.deliver_store

                # pasting delivery: its components go back to their stores (the pasting item never left stock)
                if restore_on_delete(chalan_dtl):
                    chalan_id_ref.add(chalan_dtl.chalan_id_id)
                    chalan_dtl.delete()
                    continue

                # this chalan row must now have moved 0: what is still out comes back
                sync_line(item_instance, store_instance, 0,
                          source_type='CHALAN', source_id=chalan_dtl.chalan_id_id,
                          source_line=chalan_dtl.chanaldtl_id, action='DELETE',
                          legacy_qty=-net_qty, user=request.user)

                chalan_id_ref.add(chalan_dtl.chalan_id_id)
                chalan_dtl.delete()

            # Remove chalan headers that now have no detail rows left
            for chalan_id in chalan_id_ref:
                if not delivery_Chalandtl_list.objects.filter(chalan_id=chalan_id).exists():
                    delivery_Chalan_list.objects.filter(chalan_id=chalan_id).delete()

        # Outside the atomic block — only runs if everything above committed
        save_notification_data_json()

        return JsonResponse({
            'success': True,
            'msg': 'Successfully deleted and cleaned up empty chalan headers if any.'
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'errmsg': f'Error occurred while deleting: {str(e)}'
        })


# ==================================== pasting chalan (print) ==========================================
@login_required()
def pastingDeliveryChalan(request):
    """Pasting Chalan copy: the components that left the stores for the pasting items of a chalan."""
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id
    org_id = request.GET.get('org_id')
    chalan_id = request.GET.get('chalan_id')

    sales = invoice_list.objects.filter(inv_id=id).first()
    chalan = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first() if chalan_id else None
    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name) if sales else ''
    transaction["create_date"] = chalan.create_date if chalan else ''
    transaction["chalan_id"] = chalan.chalan_id if chalan else ''
    transaction["is_manual_chalan"] = chalan.is_manual_chalan if chalan else False

    if chalan:
        groups = pasting_rows_for_chalan(chalan_ids=[chalan.chalan_id])
    else:
        groups = pasting_rows_for_chalan(inv_id=sales.inv_id if sales else None)
    total = sum(c['qty'] for g in groups for c in g['components'])

    # the other (non pasting) items of the same chalan, so the store copy shows everything that left
    other_qs = delivery_Chalandtl_list.objects.select_related('item_id', 'item_id__item_uom_id', 'deliver_store')
    if chalan:
        other_qs = other_qs.filter(chalan_id=chalan)
    else:
        other_qs = other_qs.filter(inv_id=sales) if sales else other_qs.none()
    other_items = []
    for d in other_qs.order_by('deliver_store__store_name', 'chanaldtl_id'):
        if pasting_delivery_dtl.objects.filter(chanaldtl_id=d).exists() or (d.item_id_id and d.item_id.is_pasting):
            continue
        net = float(d.deliver_qty or 0) - float(d.is_cancel_qty or 0)
        if net <= 0:
            continue
        other_items.append({
            'item_no': d.item_id.item_no if d.item_id_id else '',
            'item_name': d.item_id.item_name if d.item_id_id else '',
            'store_name': d.deliver_store.store_name if d.deliver_store_id else '',
            'qty': round(net, 4),
            'uom_name': d.item_id.item_uom_id.item_uom_name if d.item_id_id and d.item_id.item_uom_id_id else '',
        })
    other_total = sum(o['qty'] for o in other_items)
    carrying_costs = cap_buyer_rows(rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True)) if sales else []

    context = {
        "transaction": transaction,
        "pasting_groups": groups,
        "pasting_total_qty": total,
        "other_items": other_items,
        "other_total_qty": other_total,
        "grand_total_qty": total + other_total,
        "inv_carrying_cost": sum(c.other_exps_amt for c in carrying_costs),
        "sales": sales,
    }
    context.update(receipt_layouts.print_context(org_id or (sales.org_id_id if sales else None), 'chalan', request.GET.get('layout')))
    return render(request, 'deliver_chalan/chalan/pasting_chalan.html', context)


# ==================================== manual delivery chalan ==========================================
@login_required()
def manualDeliveryChalanManagerAPI(request):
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
    
    apprprintbtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='MANUALCHAAPPANDPACCB',
        is_active=True
    ).exists()
    
    apppenlistbtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='APPROPENLISTBTNACC',
        is_active=True
    ).exists()
    

    context = {
        'org_list': org_list,
        'billingBtn_access': billingBtn_access,
        'apprprintbtn_access': apprprintbtn_access,
        'apppenlistbtn_access': apppenlistbtn_access,
    }

    return render(request, 'deliver_chalan/manual_delivery_chalan.html', context)


@login_required()
def editUpdateManualDeliveryChalanManagerAPI(request, chalan_id=None):
    user = request.user

    if user.is_superuser:
        org_list = organizationlst.objects.filter(is_active=True)
    elif user.org_id:
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id)
    else:
        org_list = []

    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()

    apprprintbtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='MANUALCHAAPPANDPACCB',
        is_active=True
    ).exists()

    try:
        chalan_data = delivery_Chalan_list.objects.get(chalan_id=chalan_id)
    except delivery_Chalan_list.DoesNotExist:
        return render(request, 'page_notFound/page_not_found.html', status=404)

    # sudhu sobcheye kom sales_rate er item (cancel / return bad)
    first_item = pick_chalan_row(chalan_data)

    # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te change, save() hoy na
    if first_item and first_item.deliver_qty:
        first_item.deliver_qty = 1 if first_item.deliver_qty > 0 else -1

    context = {
        'org_list': org_list,
        'chalan_data': chalan_data,
        'first_item': first_item,
        'billingBtn_access': billingBtn_access,
        'apprprintbtn_access': apprprintbtn_access,
    }

    return render(request, 'deliver_chalan/edit_manual_delivery_chalan.html', context)


@login_required()
def getManualDeliveryInfoAPI(request):
    chalan_id = request.GET.get('id_chalan_id')  # Get chalan_id from the AJAX request
    org_id = request.GET.get('org_id', None)

    if not chalan_id:
        return JsonResponse({"success": False, "error": "Chalan ID is required."})

    try:
        # Fetch the related delivery info
        delivery_info = manual_delivery_info.objects.get(chalan_id=chalan_id)
    except manual_delivery_info.DoesNotExist:
        return JsonResponse({"success": False, "error": "Delivery info not found for the provided Chalan ID."})

    # Prepare the response data
    data = {
        "is_non_register": delivery_info.is_non_register,
        "is_register": delivery_info.is_register,
        "chalan_id": delivery_info.chalan_id.chalan_id if delivery_info.chalan_id else 0,
        "org_id": delivery_info.org_id.org_id if delivery_info.org_id else 0,
        "branch_id": delivery_info.branch_id.branch_id if delivery_info.branch_id else 0,
        "cash_point": delivery_info.cash_point.store_id if delivery_info.cash_point else 0,
        "reg_id": delivery_info.reg_id.reg_id if delivery_info.reg_id else 0,
        "driver_id": delivery_info.driver_id.driver_id if delivery_info.driver_id else 0,
        "driver_name": delivery_info.driver_name or "",
        "driver_mobile": delivery_info.driver_mobile or "",
        "customer_name": delivery_info.customer_name or "General Customer",
        "gender": delivery_info.gender or "",
        "mobile_number": delivery_info.mobile_number or "",
        "house_no": delivery_info.house_no or "",
        "floor_no": delivery_info.floor_no or "",
        "road_no": delivery_info.road_no or "",
        "sector_no": delivery_info.sector_no or "",
        "area": delivery_info.area or "",
        "order_no": delivery_info.order_no or "",
        "side_office_factory": delivery_info.side_office_factory or "",
        "address": delivery_info.address or "",
        "remarks": delivery_info.remarks or "",
        "emergency_person": delivery_info.emergency_person or "",
        "emergency_phone": delivery_info.emergency_phone or "",
    }

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item load hobe na
    delivery_itemdtl = pick_chalan_rows(chalan_id)

    itemdtl_data = [
        {
            "chanaldtl_id": dtl.chanaldtl_id,
            "chalan_id": dtl.chalan_id.chalan_id if dtl.chalan_id else "",
            "item_id": dtl.item_id.item_id if dtl.item_id else "",
            "item_name": dtl.item_id.item_name if dtl.item_id else "",
            "item_no": dtl.item_id.item_no if dtl.item_id else "",
            "deliver_store_id": dtl.deliver_store.store_id if dtl.deliver_store else "",
            "deliver_store": dtl.deliver_store.store_name if dtl.deliver_store else "",
            # qty sob somoy 1 (0 hole 0, minus hole -1)
            "delivery_qty": (1 if dtl.deliver_qty > 0 else -1) if dtl.deliver_qty else 0,
        }
        for dtl in delivery_itemdtl
    ]
    data["itemdtl_data"] = itemdtl_data

    # Fetch store data with optional filtering by org_id
    store_data = store.objects.filter(is_active=True)
    if org_id:
        store_data = store_data.filter(org_id=org_id)

    # Compute stock_qty for each store per item_id
    stores_qty = []
    for item in itemdtl_data:
        item_id = item["item_id"]
        for store_instance in store_data:
            # Calculate stock quantity for the current item_id and store
            stock_qty = 0
            if item_id:
                in_stock_entry = in_stock.objects.filter(item_id=item_id, store_id=store_instance).first()
                stock_qty = in_stock_entry.stock_qty if in_stock_entry else 0

            # Prepare store info for the current item_id
            stores_qty.append({
                "store_id": store_instance.store_id,
                "item_id": item_id,
                "store_name": store_instance.store_name,
                "store_no": store_instance.store_no,
                "org_id": store_instance.org_id.org_id if store_instance.org_id else "",
                "branch_id": store_instance.branch_id.branch_id if store_instance.branch_id else "",
                "is_active": store_instance.is_active,
                "stock_qty": stock_qty,  # Stock quantity for this store and item
            })

    data["stores_qty"] = stores_qty

    # Return the prepared response
    return JsonResponse({"success": True, "data": data})


# ============================================================================
# STOCK (in_stock) MUTATION POLICY
# ----------------------------------------------------------------------------
# 1) draftManualDeliveryChalanAPI            -> NEVER touches in_stock
# 2) updateDraftsManualDeliveryChalanAPI     -> NEVER touches in_stock
# 3) saveManualDeliveryChalanAPI             -> ALWAYS touches in_stock (subtract)
# 4) updateManualDeliveryChalanAPI           -> ALWAYS touches in_stock
#                                                (restore old qty, then subtract new qty)
# ============================================================================


# draft manual delivery chalan  (NO in_stock changes)
@login_required()
def draftManualDeliveryChalanAPI(request):
    resp = {'status': 'failed', 'msg': ''}
    data = request.POST
    cash_point = data.get('cash_point')
    org_id = data.get('org')
    branch_id = data.get('branchs')
    reg_id = data.get('reg_id')
    driver_id = data.get('driver_id')
    driver_name = data.get('driver_name')
    driver_mobile = data.get('driver_mobile')
    non_register = data.get('non_register', 'False') == 'True'
    register = data.get('register', 'False') == 'True'

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            cash_point_instance = store.objects.get(store_id=cash_point)

            reg_instance = in_registrations.objects.get(reg_id=reg_id) if reg_id else None
            drivers_instance = drivers_list.objects.get(driver_id=driver_id) if driver_id else None

            delivery_chalan = delivery_Chalan_list.objects.create(
                inv_id=None,
                org_id=organization_instance,
                branch_id=branch_instance,
                is_created=True,
                is_update=False,
                is_modified_item=False,
                is_out_sourceing=False,
                is_direct_or_hold=False,
                is_hold_approve=False,
                is_manual_chalan=True,
                is_approved=False,
                is_approved_by=None,
                is_approved_date=None,
                ss_creator=request.user,
                ss_modifier=request.user,
            )

            manual_delivery_info.objects.create(
                chalan_id=delivery_chalan,
                org_id=organization_instance,
                branch_id=branch_instance,
                reg_id=reg_instance,
                driver_id=drivers_instance,
                driver_name=driver_name,
                driver_mobile=driver_mobile,
                cash_point=cash_point_instance,
                is_non_register=non_register,
                is_register=register,
                customer_name=data.get('customer_name', ''),
                gender=data.get('gender', ''),
                mobile_number=data.get('mobile_number', ''),
                house_no=data.get('house_no', ''),
                floor_no=data.get('floor_no', ''),
                road_no=data.get('road_no', ''),
                sector_no=data.get('sector_no', ''),
                area=data.get('area', ''),
                order_no=data['order_no'],
                side_office_factory=data['side_off_factory'],
                address=data.get('address', ''),
                remarks=data.get('remarks', ''),
                emergency_person=data.get('emergency_person', ''),
                emergency_phone=data.get('emergency_phone', ''),
                ss_creator=request.user,
                ss_modifier=request.user
            )

            chalan_id = delivery_chalan.chalan_id

            delivery_data = list(zip(
                request.POST.getlist('item_id[]'),
                request.POST.getlist('store_id[]'),
                request.POST.getlist('delivery_qty[]'),
            ))

            for item_id, store_id, delivery_qty in delivery_data:
                item_instance = items.objects.get(item_id=item_id)
                store_instance = store.objects.get(store_id=store_id)
                delivery_qty = float(delivery_qty)

                if delivery_qty > 0:
                    delivery_Chalandtl_list.objects.create(
                        inv_id=None,
                        invdtl_id=None,
                        chalan_id=delivery_chalan,
                        del_chalan_date=timezone.now(),
                        item_id=item_instance,
                        deliver_store=store_instance,
                        deliver_qty=delivery_qty,
                        is_out_sourceing=False,
                        is_direct_or_hold=False,
                        is_hold_approve=False,
                        is_extra_item=False,
                        is_update=False,
                        ss_creator=request.user,
                        ss_modifier=request.user,
                    )

                # NOTE: intentionally NO in_stock update here (draft only)

            save_notification_data_json()

            resp['status'] = 'success'
            resp['chalan_id'] = chalan_id
    except Exception as e:
        resp['msg'] = str(e)

    return JsonResponse(resp)


# save manual delivery chalan (APPROVE) -> in_stock IS updated
@login_required()
@block_double_submit()   # double click e 2 ta document (2x stock) hobe na
def saveManualDeliveryChalanAPI(request):
    resp = {'status': 'failed', 'msg': ''}
    data = request.POST
    cash_point = data.get('cash_point')
    org_id = data.get('org')
    branch_id = data.get('branchs')
    reg_id = data.get('reg_id')
    driver_id = data.get('driver_id')
    driver_name = data.get('driver_name')
    driver_mobile = data.get('driver_mobile')
    non_register = data.get('non_register', 'False') == 'True'
    register = data.get('register', 'False') == 'True'

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            cash_point_instance = store.objects.get(store_id=cash_point)

            reg_instance = in_registrations.objects.get(reg_id=reg_id) if reg_id else None
            drivers_instance = drivers_list.objects.get(driver_id=driver_id) if driver_id else None

            delivery_chalan = delivery_Chalan_list.objects.create(
                inv_id=None,
                org_id=organization_instance,
                branch_id=branch_instance,
                is_created=True,
                is_update=False,
                is_modified_item=False,
                is_out_sourceing=False,
                is_direct_or_hold=False,
                is_hold_approve=False,
                is_manual_chalan=True,
                is_approved=True,
                is_approved_by=request.user,
                is_approved_date=timezone.now().date(),
                ss_creator=request.user,
                ss_modifier=request.user,
            )

            manual_delivery_info.objects.create(
                chalan_id=delivery_chalan,
                org_id=organization_instance,
                branch_id=branch_instance,
                reg_id=reg_instance,
                driver_id=drivers_instance,
                driver_name=driver_name,
                driver_mobile=driver_mobile,
                cash_point=cash_point_instance,
                is_non_register=non_register,
                is_register=register,
                customer_name=data.get('customer_name', ''),
                gender=data.get('gender', ''),
                mobile_number=data.get('mobile_number', ''),
                house_no=data.get('house_no', ''),
                floor_no=data.get('floor_no', ''),
                road_no=data.get('road_no', ''),
                sector_no=data.get('sector_no', ''),
                area=data.get('area', ''),
                order_no=data['order_no'],
                side_office_factory=data['side_off_factory'],
                address=data.get('address', ''),
                remarks=data.get('remarks', ''),
                emergency_person=data.get('emergency_person', ''),
                emergency_phone=data.get('emergency_phone', ''),
                ss_creator=request.user,
                ss_modifier=request.user
            )

            chalan_id = delivery_chalan.chalan_id

            delivery_data = list(zip(
                request.POST.getlist('item_id[]'),
                request.POST.getlist('store_id[]'),
                request.POST.getlist('delivery_qty[]'),
            ))

            for item_id, store_id, delivery_qty in delivery_data:
                item_instance = items.objects.get(item_id=item_id)
                store_instance = store.objects.get(store_id=store_id)
                delivery_qty = float(delivery_qty)

                if delivery_qty > 0:
                    manual_dtl = delivery_Chalandtl_list.objects.create(
                        inv_id=None,
                        invdtl_id=None,
                        chalan_id=delivery_chalan,
                        del_chalan_date=timezone.now(),
                        item_id=item_instance,
                        deliver_store=store_instance,
                        deliver_qty=delivery_qty,
                        is_out_sourceing=False,
                        is_direct_or_hold=False,
                        is_hold_approve=False,
                        is_extra_item=False,
                        is_update=False,
                        ss_creator=request.user,
                        ss_modifier=request.user,
                    )

                    # --- stock out (approved/save only), ledger line = this manual chalan row ---
                    sync_line(item_instance, store_instance, -delivery_qty,
                              source_type='MANUAL_CHALAN', source_id=delivery_chalan.chalan_id,
                              source_line=manual_dtl.chanaldtl_id, action='DELIVERY',
                              user=request.user, org=organization_instance)

            save_notification_data_json()

            resp['status'] = 'success'
            resp['chalan_id'] = chalan_id
    except Exception as e:
        resp['msg'] = str(e)

    return JsonResponse(resp)


# ====================================================================
# draft update manual delivery chalan (NO in_stock changes)
@login_required()
def updateDraftsManualDeliveryChalanAPI(request):
    resp = {'status': 'failed', 'msg': ''}
    data = request.POST
    id_chalan_id = data.get('id_chalan_id')
    cash_point = data.get('cash_point')
    org_id = data.get('input_org')
    branch_id = data.get('input_branchs')
    reg_id = data.get('reg_id')
    driver_id = data.get('driver_id')
    driver_name = data.get('driver_name')
    driver_mobile = data.get('driver_mobile')
    non_register = data.get('non_register', 'False') == 'True'
    register = data.get('register', 'False') == 'True'

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            cash_point_instance = store.objects.get(store_id=cash_point)

            reg_instance = in_registrations.objects.get(reg_id=reg_id) if reg_id else None
            drivers_instance = drivers_list.objects.get(driver_id=driver_id) if driver_id else None

            if id_chalan_id:
                delivery_chalan = delivery_Chalan_list.objects.get(chalan_id=id_chalan_id)
                delivery_chalan.org_id = organization_instance
                delivery_chalan.branch_id = branch_instance
                delivery_chalan.ss_modifier = request.user
                delivery_chalan.save(update_fields=['org_id', 'branch_id', 'ss_modifier'])
            else:
                delivery_chalan = delivery_Chalan_list.objects.create(
                    inv_id=None,
                    org_id=organization_instance,
                    branch_id=branch_instance,
                    is_created=True,
                    is_update=False,
                    is_modified_item=False,
                    is_out_sourceing=False,
                    is_direct_or_hold=False,
                    is_hold_approve=False,
                    is_manual_chalan=True,
                    is_approved=False,
                    is_approved_by=None,
                    is_approved_date=None,
                    ss_creator=request.user,
                    ss_modifier=request.user,
                )

            manual_delivery_info.objects.update_or_create(
                chalan_id=delivery_chalan,
                defaults={
                    'org_id': organization_instance,
                    'branch_id': branch_instance,
                    'reg_id': reg_instance,
                    'driver_id': drivers_instance,
                    'driver_name': driver_name,
                    'driver_mobile': driver_mobile,
                    'cash_point': cash_point_instance,
                    'is_non_register': non_register,
                    'is_register': register,
                    'customer_name': data.get('customer_name', ''),
                    'gender': data.get('gender', ''),
                    'mobile_number': data.get('mobile_number', ''),
                    'house_no': data.get('house_no', ''),
                    'floor_no': data.get('floor_no', ''),
                    'road_no': data.get('road_no', ''),
                    'sector_no': data.get('sector_no', ''),
                    'area': data.get('area', ''),
                    'side_office_factory': data.get('side_off_factory', ''),
                    'order_no': data.get('order_no', ''),
                    'address': data.get('address', ''),
                    'remarks': data.get('remarks', ''),
                    'emergency_person': data.get('emergency_person', ''),
                    'emergency_phone': data.get('emergency_phone', ''),
                    'ss_modifier': request.user,
                }
            )

            # Remove old delivery details if updating (NO in_stock restore here - draft only)
            tot_del_qty = 0
            if id_chalan_id:
                del_chalandtl = delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan)
                for dtls in del_chalandtl:
                    tot_del_qty += dtls.deliver_qty
                    dtls.delete()
                # NOTE: no in_stock changes - old quantities are simply discarded

            # Handle new delivery details
            delivery_data = list(zip(
                request.POST.getlist('item_id[]'),
                request.POST.getlist('store_id[]'),
                request.POST.getlist('delivery_qty[]'),
            ))

            for item_id, store_id, delivery_qty in delivery_data:
                item_instance = items.objects.get(item_id=item_id)
                store_instance = store.objects.get(store_id=store_id)
                delivery_qty = float(delivery_qty)

                if delivery_qty > 0:
                    delivery_Chalandtl_list.objects.create(
                        inv_id=None,
                        invdtl_id=None,
                        chalan_id=delivery_chalan,
                        del_chalan_date=timezone.now(),
                        item_id=item_instance,
                        deliver_store=store_instance,
                        deliver_qty=delivery_qty,
                        is_out_sourceing=False,
                        is_direct_or_hold=False,
                        is_hold_approve=False,
                        is_extra_item=False,
                        is_update=False,
                        ss_creator=request.user,
                        ss_modifier=request.user,
                    )

                # NOTE: intentionally NO in_stock update here (draft only)

            save_notification_data_json()

            resp['status'] = 'success'
            resp['msg'] = f'Draft updated successfully. Total previous qty removed: {tot_del_qty}'
            resp['chalan_id'] = delivery_chalan.chalan_id

    except Exception as e:
        resp['msg'] = str(e)

    return JsonResponse(resp)


@login_required()
@block_double_submit()   # double click e 2 ta document (2x stock) hobe na
def updateManualDeliveryChalanAPI(request):
    resp = {'status': 'failed', 'msg': ''}
    data = request.POST
    id_chalan_id = data.get('id_chalan_id')
    cash_point = data.get('cash_point')
    org_id = data.get('input_org')
    branch_id = data.get('input_branchs')
    reg_id = data.get('reg_id')
    driver_id = data.get('driver_id')
    driver_name = data.get('driver_name')
    driver_mobile = data.get('driver_mobile')
    non_register = data.get('non_register', 'False') == 'True'
    register = data.get('register', 'False') == 'True'
 
    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            cash_point_instance = store.objects.get(store_id=cash_point)
 
            reg_instance = in_registrations.objects.get(reg_id=reg_id) if reg_id else None
            drivers_instance = drivers_list.objects.get(driver_id=driver_id) if driver_id else None
 
            # --- Resolve / create the chalan, capturing its PREVIOUS approval
            #     state BEFORE we overwrite it (this decides whether old stock
            #     impact needs to be restored) ---
            if id_chalan_id:
                delivery_chalan = delivery_Chalan_list.objects.select_for_update().get(chalan_id=id_chalan_id)
                was_approved = bool(delivery_chalan.is_approved)
 
                delivery_chalan.org_id = organization_instance
                delivery_chalan.branch_id = branch_instance
                delivery_chalan.is_approved = True
                delivery_chalan.is_approved_by = request.user
                delivery_chalan.is_approved_date = timezone.now().date()
                delivery_chalan.ss_modifier = request.user
                delivery_chalan.save(update_fields=[
                    'org_id', 'branch_id', 'is_approved',
                    'is_approved_by', 'is_approved_date', 'ss_modifier',
                ])
            else:
                delivery_chalan = delivery_Chalan_list.objects.create(
                    inv_id=None,
                    org_id=organization_instance,
                    branch_id=branch_instance,
                    is_created=True,
                    is_update=False,
                    is_modified_item=False,
                    is_out_sourceing=False,
                    is_direct_or_hold=False,
                    is_hold_approve=False,
                    is_manual_chalan=True,
                    is_approved=True,
                    is_approved_by=request.user,
                    is_approved_date=timezone.now().date(),
                    ss_creator=request.user,
                    ss_modifier=request.user,
                )
                was_approved = False  # brand new chalan -> nothing to have touched stock yet
 
            manual_delivery_info.objects.update_or_create(
                chalan_id=delivery_chalan,
                defaults={
                    'org_id': organization_instance,
                    'branch_id': branch_instance,
                    'reg_id': reg_instance,
                    'driver_id': drivers_instance,
                    'driver_name': driver_name,
                    'driver_mobile': driver_mobile,
                    'cash_point': cash_point_instance,
                    'is_non_register': non_register,
                    'is_register': register,
                    'customer_name': data.get('customer_name', ''),
                    'gender': data.get('gender', ''),
                    'mobile_number': data.get('mobile_number', ''),
                    'house_no': data.get('house_no', ''),
                    'floor_no': data.get('floor_no', ''),
                    'road_no': data.get('road_no', ''),
                    'sector_no': data.get('sector_no', ''),
                    'area': data.get('area', ''),
                    'side_office_factory': data.get('side_off_factory', ''),
                    'order_no': data.get('order_no', ''),
                    'address': data.get('address', ''),
                    'remarks': data.get('remarks', ''),
                    'emergency_person': data.get('emergency_person', ''),
                    'emergency_phone': data.get('emergency_phone', ''),
                    'ss_modifier': request.user,
                }
            )
 
            # --- If this chalan previously affected stock (was_approved),
            #     restore every old detail row's quantity back into stock
            #     BEFORE deleting them. If it was never approved, the old
            #     rows never touched stock, so nothing needs restoring. ---
            if id_chalan_id:
                old_details = delivery_Chalandtl_list.objects.select_for_update().filter(
                    chalan_id=delivery_chalan
                )
                for dtls in old_details:
                    # old row must now have moved 0. If the chalan was approved the old code had taken
                    # -(deliver - cancel) out; a draft / unapproved chalan had taken nothing.
                    legacy = -(float(dtls.deliver_qty or 0) - float(dtls.is_cancel_qty or 0)) if was_approved else 0
                    sync_line(dtls.item_id, dtls.deliver_store, 0,
                              source_type='MANUAL_CHALAN', source_id=delivery_chalan.chalan_id,
                              source_line=dtls.chanaldtl_id, action='EDIT',
                              legacy_qty=legacy, user=request.user)
                old_details.delete()
 
            # --- Create new delivery detail rows and subtract the new
            #     quantity from stock, unconditionally ---
            delivery_data = list(zip(
                request.POST.getlist('item_id[]'),
                request.POST.getlist('store_id[]'),
                request.POST.getlist('delivery_qty[]'),
            ))
 
            for item_id, store_id, delivery_qty in delivery_data:
                item_instance = items.objects.get(item_id=item_id)
                store_instance = store.objects.get(store_id=store_id)
                delivery_qty = float(delivery_qty)
 
                if delivery_qty > 0:
                    new_dtl = delivery_Chalandtl_list.objects.create(
                        inv_id=None,
                        invdtl_id=None,
                        chalan_id=delivery_chalan,
                        del_chalan_date=timezone.now(),
                        item_id=item_instance,
                        deliver_store=store_instance,
                        deliver_qty=delivery_qty,
                        is_out_sourceing=False,
                        is_direct_or_hold=False,
                        is_hold_approve=False,
                        is_extra_item=False,
                        is_update=False,
                        ss_creator=request.user,
                        ss_modifier=request.user,
                    )
                    sync_line(item_instance, store_instance, -delivery_qty,
                              source_type='MANUAL_CHALAN', source_id=delivery_chalan.chalan_id,
                              source_line=new_dtl.chanaldtl_id, action='DELIVERY',
                              user=request.user, org=organization_instance)
 
            save_notification_data_json()
 
            resp['status'] = 'success'
            resp['msg'] = 'Chalan updated successfully.'
            resp['chalan_id'] = delivery_chalan.chalan_id
 
    except Exception as e:
        resp['msg'] = str(e)
 
    return JsonResponse(resp)

@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def deleteManualDeliveryChalanDtlsAPI(request, chanaldtl_id):
    try:
        with transaction.atomic():
            chalan_detail = delivery_Chalandtl_list.objects.select_for_update().filter(chanaldtl_id=chanaldtl_id).first()
            if not chalan_detail:
                return JsonResponse({'success': False, 'errmsg': f'chalan detail ID {chanaldtl_id} not found.'})

            chalan_id_ref = chalan_detail.chalan_id  # This is an object
            # lock the chalan header: approve / unapprove / edit of the same chalan wait here
            chalan_obj = delivery_Chalan_list.objects.select_for_update().filter(pk=chalan_detail.chalan_id_id).first()

            # Stock comes back ONLY if this chalan is approved (a draft never took stock out,
            # an unapproved chalan already gave it back at unapprove)
            if chalan_obj is not None and chalan_obj.is_approved and chalan_detail.item_id_id and chalan_detail.deliver_store_id:
                out_qty = float(chalan_detail.deliver_qty or 0) - float(chalan_detail.is_cancel_qty or 0)
                sync_line(chalan_detail.item_id, chalan_detail.deliver_store, 0,
                          source_type='MANUAL_CHALAN', source_id=chalan_detail.chalan_id_id,
                          source_line=chalan_detail.chanaldtl_id, action='DELETE',
                          legacy_qty=-out_qty, user=request.user)

            chalan_detail.delete()

            # no detail left: delete header and manual info
            if not delivery_Chalandtl_list.objects.filter(chalan_id=chalan_id_ref).exists():
                manual_delivery_info.objects.filter(chalan_id=chalan_id_ref.chalan_id).delete()
                delivery_Chalan_list.objects.filter(chalan_id=chalan_id_ref.chalan_id).delete()

        # Update notification JSON after commit
        save_notification_data_json()
        return JsonResponse({'success': True, 'msg': 'Successfully deleted.'})

    except Exception as e:
        return JsonResponse({'success': False, 'errmsg': f'Error occurred while deleting: {str(e)}'})


# ==================================== delivery chalan ==========================================

@login_required()
def deliveryChalan(request):
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id
    org_id = request.GET.get('org_id')
    chalan_id = request.GET.get('chalan_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    sales = invoice_list.objects.filter(inv_id=id).first()
    chalan = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first()
    if sales is None or chalan is None:
        return HttpResponse('Invoice or chalan not found.', status=404)

    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name)

    # Include chalan info
    transaction["create_date"] = chalan.create_date
    transaction["chalan_id"] = chalan.chalan_id
    transaction["is_manual_chalan"] = chalan.is_manual_chalan

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
    ItemList = pick_chalan_rows(chalan)
    carrying_costs = cap_buyer_rows(rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True))  # buyer carrying 100 er beshi na

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0
    inv_carrying_cost = sum(cost.other_exps_amt for cost in carrying_costs)

    for item in ItemList:
        # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te hisab, save() hoy na
        qty = (1 if item.deliver_qty > 0 else -1) if item.deliver_qty else 0

        # invoice item ta puro cancel hole 0
        detail = item.invdtl_id
        if detail and detail.is_cancel_qty and abs(detail.qty - detail.is_cancel_qty) < 1e-9:
            qty = 0

        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''

        grouped_items[store_name][item.item_id]['total_deliver_qty'] += qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += qty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, store_items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in store_items.items():
            aggregated_items[store_name].append({
                'sl': sl,
                'item_id': item_id,
                'item_name': details['item_name'],
                'item_uom': details['item_uom'],
                'total_deliver_qty': details['total_deliver_qty']
            })
            sl += 1

    context = {
        "transaction": transaction,
        "grouped_salesItems": aggregated_items,
        'grand_total_qty': grand_total_qty,
        "inv_carrying_cost": inv_carrying_cost,
        "sales": sales,
    }

    # print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    context.update(receipt_layouts.print_context(org_id, 'chalan', request.GET.get('layout')))

    return render(request, template_chalan, context)


@login_required()
def manualDeliveryChalanReceipts(request):
    id = request.GET.get('id')
    org_id = request.GET.get('org_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    chalan_instance = delivery_Chalan_list.objects.filter(chalan_id=id).first()
    if chalan_instance is None:
        return HttpResponse('Chalan not found.', status=404)

    sales = manual_delivery_info.objects.filter(chalan_id=chalan_instance).first()
    transaction = {}
    if sales:
        for field in manual_delivery_info._meta.get_fields():
            if field.related_model is None:
                transaction[field.name] = getattr(sales, field.name)
            else:
                related_obj = getattr(sales, field.name)
                transaction[field.name] = str(related_obj) if related_obj else ''

    # Include chalan info
    transaction["create_date"] = chalan_instance.create_date
    transaction["chalan_id"] = chalan_instance.chalan_id
    transaction["is_manual_chalan"] = chalan_instance.is_manual_chalan
    # manual chalan e invoice nai: template er {{ transaction.inv_no|default:transaction.inv_id }} jate error na dey
    transaction.setdefault("inv_no", "")
    transaction.setdefault("inv_id", "")

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
    ItemList = pick_chalan_rows(chalan_instance)

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0

    for item in ItemList:
        # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te hisab, save() hoy na
        qty = (1 if item.deliver_qty > 0 else -1) if item.deliver_qty else 0

        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''

        grouped_items[store_name][item.item_id]['total_deliver_qty'] += qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += qty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, store_items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in store_items.items():
            aggregated_items[store_name].append({
                'sl': sl,
                'item_id': item_id,
                'item_name': details['item_name'],
                'item_uom': details['item_uom'],
                'total_deliver_qty': details['total_deliver_qty']
            })
            sl += 1

    context = {
        "transaction": transaction,
        "grouped_salesItems": aggregated_items,
        'grand_total_qty': grand_total_qty,
        "sales": sales,
    }

    # print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    context.update(receipt_layouts.print_context(org_id, 'chalan', request.GET.get('layout')))

    return render(request, template_chalan, context)


@login_required()
def deliveryChalan(request):
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id
    org_id = request.GET.get('org_id')
    chalan_id = request.GET.get('chalan_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    sales = invoice_list.objects.filter(inv_id=id).first()
    chalan = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first()
    if sales is None or chalan is None:
        return HttpResponse('Invoice or chalan not found.', status=404)

    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name)

    # Include chalan info
    transaction["create_date"] = chalan.create_date
    transaction["chalan_id"] = chalan.chalan_id
    transaction["is_manual_chalan"] = chalan.is_manual_chalan

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
    ItemList = pick_chalan_rows(chalan)
    carrying_costs = cap_buyer_rows(rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True))  # buyer carrying 100 er beshi na

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0
    inv_carrying_cost = sum(cost.other_exps_amt for cost in carrying_costs)

    for item in ItemList:
        # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te hisab, save() hoy na
        qty = (1 if item.deliver_qty > 0 else -1) if item.deliver_qty else 0

        # invoice item ta puro cancel hole 0
        detail = item.invdtl_id
        if detail and detail.is_cancel_qty and abs(detail.qty - detail.is_cancel_qty) < 1e-9:
            qty = 0

        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''

        grouped_items[store_name][item.item_id]['total_deliver_qty'] += qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += qty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, store_items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in store_items.items():
            aggregated_items[store_name].append({
                'sl': sl,
                'item_id': item_id,
                'item_name': details['item_name'],
                'item_uom': details['item_uom'],
                'total_deliver_qty': details['total_deliver_qty']
            })
            sl += 1

    context = {
        "transaction": transaction,
        "grouped_salesItems": aggregated_items,
        'grand_total_qty': grand_total_qty,
        "inv_carrying_cost": inv_carrying_cost,
        "sales": sales,
    }

    # print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    context.update(receipt_layouts.print_context(org_id, 'chalan', request.GET.get('layout')))

    return render(request, template_chalan, context)


@login_required()
def manualDeliveryChalanReceipts(request):
    id = request.GET.get('id')
    org_id = request.GET.get('org_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    chalan_instance = delivery_Chalan_list.objects.filter(chalan_id=id).first()
    if chalan_instance is None:
        return HttpResponse('Chalan not found.', status=404)

    sales = manual_delivery_info.objects.filter(chalan_id=chalan_instance).first()
    transaction = {}
    if sales:
        for field in manual_delivery_info._meta.get_fields():
            if field.related_model is None:
                transaction[field.name] = getattr(sales, field.name)
            else:
                related_obj = getattr(sales, field.name)
                transaction[field.name] = str(related_obj) if related_obj else ''

    # Include chalan info
    transaction["create_date"] = chalan_instance.create_date
    transaction["chalan_id"] = chalan_instance.chalan_id
    transaction["is_manual_chalan"] = chalan_instance.is_manual_chalan
    # manual chalan e invoice nai: template er {{ transaction.inv_no|default:transaction.inv_id }} jate error na dey
    transaction.setdefault("inv_no", "")
    transaction.setdefault("inv_id", "")

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
    ItemList = pick_chalan_rows(chalan_instance)

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0

    for item in ItemList:
        # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te hisab, save() hoy na
        qty = (1 if item.deliver_qty > 0 else -1) if item.deliver_qty else 0

        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''

        grouped_items[store_name][item.item_id]['total_deliver_qty'] += qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += qty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, store_items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in store_items.items():
            aggregated_items[store_name].append({
                'sl': sl,
                'item_id': item_id,
                'item_name': details['item_name'],
                'item_uom': details['item_uom'],
                'total_deliver_qty': details['total_deliver_qty']
            })
            sl += 1

    context = {
        "transaction": transaction,
        "grouped_salesItems": aggregated_items,
        'grand_total_qty': grand_total_qty,
        "sales": sales,
    }

    # print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    context.update(receipt_layouts.print_context(org_id, 'chalan', request.GET.get('layout')))

    return render(request, template_chalan, context)


@login_required()
def deliveryChalanModifiedItems(request):
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id
    chalan_id = request.GET.get('chalan_id')

    sales = invoice_list.objects.filter(inv_id=id).first()
    chalan = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first()
    if sales is None or chalan is None:
        return HttpResponse('Invoice or chalan not found.', status=404)

    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name)

    # Include chalan info
    transaction["create_date"] = chalan.create_date
    transaction["chalan_id"] = chalan.chalan_id
    transaction["is_manual_chalan"] = chalan.is_manual_chalan

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
    ItemList = pick_chalan_rows(chalan)
    carrying_costs = cap_buyer_rows(rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True))  # buyer carrying 100 er beshi na

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0
    inv_carrying_cost = sum(cost.other_exps_amt for cost in carrying_costs)

    for item in ItemList:
        # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te hisab, save() hoy na
        qty = (1 if item.deliver_qty > 0 else -1) if item.deliver_qty else 0

        # invoice item ta puro cancel hole 0
        detail = item.invdtl_id
        if detail and detail.is_cancel_qty and abs(detail.qty - detail.is_cancel_qty) < 1e-9:
            qty = 0

        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        # modified invoice hole invoice item er name, na hole item master er name
        if item.inv_id and item.inv_id.is_modified_item:
            item_name = (detail.item_name or '') if detail else ''
        else:
            item_name = (item.item_id.item_name or '') if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''

        grouped_items[store_name][item.item_id]['total_deliver_qty'] += qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += qty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, store_items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in store_items.items():
            aggregated_items[store_name].append({
                'sl': sl,
                'item_id': item_id,
                'item_name': details['item_name'],
                'item_uom': details['item_uom'],
                'total_deliver_qty': details['total_deliver_qty']
            })
            sl += 1

    context = {
        "transaction": transaction,
        "grouped_salesItems": aggregated_items,
        'grand_total_qty': grand_total_qty,
        "inv_carrying_cost": inv_carrying_cost,
        "sales": sales,
    }

    # print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    context.update(receipt_layouts.print_context(sales.org_id_id, 'chalan', request.GET.get('layout')))

    return render(request, 'deliver_chalan/chalan/board_chalan_modify_item.html', context)


@login_required()
def manualDeliveryChalanReceipts(request):
    id = request.GET.get('id')
    org_id = request.GET.get('org_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    chalan_instance = delivery_Chalan_list.objects.filter(chalan_id=id).first()
    if chalan_instance is None:
        return HttpResponse('Chalan not found.', status=404)

    sales = manual_delivery_info.objects.filter(chalan_id=chalan_instance).first()
    transaction = {}
    if sales:
        for field in manual_delivery_info._meta.get_fields():
            if field.related_model is None:
                transaction[field.name] = getattr(sales, field.name)
            else:
                related_obj = getattr(sales, field.name)
                transaction[field.name] = str(related_obj) if related_obj else ''

    # Include chalan info
    transaction["create_date"] = chalan_instance.create_date
    transaction["chalan_id"] = chalan_instance.chalan_id
    transaction["is_manual_chalan"] = chalan_instance.is_manual_chalan
    # manual chalan e invoice nai: template er {{ transaction.inv_no|default:transaction.inv_id }} jate error na dey
    transaction.setdefault("inv_no", "")
    transaction.setdefault("inv_id", "")

    # sudhu sobcheye kom sales_rate er item (cancel / return bad), baki item asbe na
    ItemList = pick_chalan_rows(chalan_instance)

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0

    for item in ItemList:
        # qty sob somoy 1 (0 hole 0, minus hole -1). Memory te hisab, save() hoy na
        qty = (1 if item.deliver_qty > 0 else -1) if item.deliver_qty else 0

        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''

        grouped_items[store_name][item.item_id]['total_deliver_qty'] += qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += qty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, store_items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in store_items.items():
            aggregated_items[store_name].append({
                'sl': sl,
                'item_id': item_id,
                'item_name': details['item_name'],
                'item_uom': details['item_uom'],
                'total_deliver_qty': details['total_deliver_qty']
            })
            sl += 1

    context = {
        "transaction": transaction,
        "grouped_salesItems": aggregated_items,
        'grand_total_qty': grand_total_qty,
        "sales": sales,
    }

    # print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    context.update(receipt_layouts.print_context(org_id, 'chalan', request.GET.get('layout')))

    return render(request, template_chalan, context)

@login_required()
def unApprovedManualDeliveryChalanAPI(request):
    chalan_data = {}
    if request.method == 'GET':
        data = request.GET
        chalan_id = ''
        if 'chalan_id' in data:
            chalan_id = data['chalan_id']
        if chalan_id.isnumeric() and int(chalan_id) > 0:
            chalan_data = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first()

    context = {
        'chalan_data': chalan_data,
    }
    return render(request, 'deliver_chalan/confirmations.html', context)


@csrf_exempt
@login_required()
def unApprovedManualDeliveryChalanDetailsAPI(request):
    """
    POST params:
        chalan_id : pk of delivery_Chalan_list

    Effects:
        1. delivery_Chalan_list  -> is_approved=False, is_approved_by=None, is_approved_date=None
        2. delivery_Chalandtl_list -> for each (item_id, deliver_store) group under this chalan,
           total_qty = SUM(deliver_qty - is_cancel_qty)
        3. in_stock.stock_qty += total_qty  (locked with select_for_update to avoid race conditions)
    """
    if request.method != 'POST':
        return JsonResponse({'errmsg': 'Invalid request method.'}, status=405)

    chalan_id = request.POST.get('chalan_id')
    if not chalan_id:
        return JsonResponse({'errmsg': 'Chalan ID is required.'}, status=400)

    try:
        with transaction.atomic():
            # Lock the chalan header row
            chalan_obj = delivery_Chalan_list.objects.select_for_update().get(pk=chalan_id)

            if not chalan_obj.is_approved:
                return JsonResponse({'errmsg': 'This chalan is already unapproved.'}, status=400)

            # 1. Reset approval fields
            chalan_obj.is_approved = False
            chalan_obj.is_approved_by = None
            chalan_obj.is_approved_date = None
            chalan_obj.save(update_fields=['is_approved', 'is_approved_by', 'is_approved_date'])

            # 2. Lock every detail row belonging to this chalan (no GROUP BY here —
            #    Postgres does not allow SELECT ... FOR UPDATE with aggregate/GROUP BY)
            dtl_qs = delivery_Chalandtl_list.objects.select_for_update().filter(chalan_id=chalan_obj)

            if not dtl_qs.exists():
                return JsonResponse({'errmsg': 'No delivery details found for this chalan.'}, status=400)

            # 3. Every row must now have moved 0: what is still out goes back to the store it left
            for dtl in dtl_qs:
                if not dtl.item_id_id or not dtl.deliver_store_id:
                    continue
                out_qty = float(dtl.deliver_qty or 0) - float(dtl.is_cancel_qty or 0)
                sync_line(dtl.item_id, dtl.deliver_store, 0,
                          source_type='MANUAL_CHALAN', source_id=chalan_obj.chalan_id,
                          source_line=dtl.chanaldtl_id, action='UNAPPROVE',
                          legacy_qty=-out_qty, user=request.user)

            save_notification_data_json()

        return JsonResponse({'msg': 'Chalan unapproved and stock updated successfully.'})

    except delivery_Chalan_list.DoesNotExist:
        return JsonResponse({'errmsg': 'Chalan not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'errmsg': str(e)}, status=500)