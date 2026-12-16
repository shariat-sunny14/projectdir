import sys
import json
import traceback
from collections import defaultdict
from num2words import num2words
from pickle import FALSE
from datetime import datetime
from django.db.models import Q, Sum, F, ExpressionWrapper, FloatField, Count
from django.db import transaction
from django.db.models import Prefetch
from django.db.models import OuterRef, Subquery, Value, CharField
from django.db.models.functions import Coalesce, Cast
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
                              components_for_page, delivered_components, delivered_stores_of,
                              delivered_by_component, page_sent_components, plan_component_delivery)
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
from . models import delivery_Chalan_list, delivery_Chalandtl_list, manual_delivery_info
from .stock_guard import ChalanStockBlocked, ChalanRowShort, row_stock_short, StockDryRun, dry_run_response
from .due_guard import due_chalan_block, request_approval, invoice_dues, set_approval, bust_due_alerts, start_q, listed_q, due_blocks_bulk
from .models import due_chalan_approval
from datetime import timedelta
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


# ---- server-side paging helpers (DataTables serverSide protocol) ----
def _dt_paging_params(request):
    """Read draw / start / length / search[value] sent by DataTables (serverSide)."""
    try:
        draw = int(request.GET.get('draw', 1))
    except (TypeError, ValueError):
        draw = 1
    try:
        start = max(int(request.GET.get('start', 0)), 0)
    except (TypeError, ValueError):
        start = 0
    try:
        length = int(request.GET.get('length', 100))
    except (TypeError, ValueError):
        length = 100
    search = (request.GET.get('search[value]') or request.GET.get('search') or '').strip()
    if 'draw' not in request.GET:
        # old callers (no DataTables paging) still get every row, same as before
        start, length = 0, -1
    return draw, start, length, search


def _dt_page(qs, start, length):
    """Slice one page; length -1 means 'All'."""
    if length is None or length < 0:
        return qs[start:]
    return qs[start:start + length]


# pending invoice list (server-side paging + search)
@login_required()
def fetchDeliveryChalanPendingDataAPI(request):
    filter_org = request.GET.get('filter_org')
    filter_branch = request.GET.get('filter_branch')
    start_date = parse_date(request.GET.get('start_form') or '')
    end_date = parse_date(request.GET.get('end_to') or '')
    draw, start, length, search = _dt_paging_params(request)

    inv_list = invoice_list.objects.all()
    if filter_org:
        inv_list = inv_list.filter(org_id=filter_org)
    if filter_branch:
        inv_list = inv_list.filter(branch_id=filter_branch)
    # Pending List: From / To (invoice date) diye filter. Purono pending dekhte From date pichone din.
    if start_date:
        inv_list = inv_list.filter(invoice_date__gte=start_date)
    if end_date:
        inv_list = inv_list.filter(invoice_date__lte=end_date)

    # total_qty = Sum(qty - is_cancel_qty) of sold lines (item-return rows are not delivered)
    total_sq = (invoicedtl_list.objects
                .filter(inv_id=OuterRef('pk'), is_return=False)
                .exclude(item_id__is_not_allow_chalan=True)   # "Not Allow Chalan" item: chalan hobe na, pending e o na
                .values('inv_id')
                .annotate(t=Sum(ExpressionWrapper(F('qty') - F('is_cancel_qty'), output_field=FloatField())))
                .values('t'))
    # delivered_qty = Sum(deliver_qty - is_cancel_qty)
    delivered_sq = (delivery_Chalandtl_list.objects
                    .filter(inv_id=OuterRef('pk'))
                    .exclude(item_id__is_not_allow_chalan=True)
                    .values('inv_id')
                    .annotate(d=Sum(ExpressionWrapper(F('deliver_qty') - F('is_cancel_qty'), output_field=FloatField())))
                    .values('d'))

    inv_list = inv_list.annotate(
        total_qty=Coalesce(Subquery(total_sq, output_field=FloatField()), Value(0.0), output_field=FloatField()),
        delivered_qty=Coalesce(Subquery(delivered_sq, output_field=FloatField()), Value(0.0), output_field=FloatField()),
    ).filter(total_qty__gt=F('delivered_qty'))

    records_total = inv_list.count()

    if search:
        inv_list = inv_list.annotate(inv_id_str=Cast('inv_id', output_field=CharField())).filter(
            Q(inv_id_str__icontains=search) |
            Q(inv_no__icontains=search) |
            Q(customer_name__icontains=search) |
            Q(mobile_number__icontains=search) |
            Q(address__icontains=search) |
            Q(reg_id__full_name__icontains=search) |
            Q(reg_id__mobile_number__icontains=search) |
            Q(reg_id__address__icontains=search) |
            Q(ss_creator__username__icontains=search)
        )
        records_filtered = inv_list.count()
    else:
        records_filtered = records_total

    page = list(_dt_page(
        inv_list.select_related('reg_id', 'ss_creator', 'branch_id').order_by('-invoice_date', '-inv_id'),
        start, length))

    # Due Bill Chalan Not Allow: ei user er jonno kon invoice er chalan atkano (list e badge + Request button)
    try:
        blocks = due_blocks_bulk(page, request.user)
    except Exception:
        traceback.print_exc()
        blocks = {}
    can_request = _due_req_allowed(request.user) if blocks else False

    data = []
    for invs in page:
        has_reg = bool(invs.reg_id and invs.reg_id.reg_id)
        total_qty = invs.total_qty or 0
        delivered_qty = invs.delivered_qty or 0
        data.append({
            'inv_id': invs.inv_id if invs.inv_id else '',
            'inv_no': invs.inv_no or invs.inv_id,
            'invoice_date': invs.invoice_date,
            'customer_name': invs.reg_id.full_name if has_reg else invs.customer_name,
            'mobile': invs.reg_id.mobile_number if has_reg else invs.mobile_number,
            'address': invs.reg_id.address if has_reg else invs.address,
            'ss_creator': invs.ss_creator.username if invs.ss_creator else '',
            'is_modified': invs.is_modified_item,
            'total_qty': total_qty,
            'delivered_qty': delivered_qty,
            'pending_qty': total_qty - delivered_qty,
            'due_block': blocks.get(invs.inv_id),
            'can_request': can_request,
        })

    return JsonResponse({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


# delivered lists (server-side paging + search)
@login_required()
def fetchDeliveryChalanDataAPI(request):
    user = request.user
    filter_org = request.GET.get('filter_org')
    filter_branch = request.GET.get('filter_branch')
    start_date = parse_date(request.GET.get('start_form') or '')
    end_date = parse_date(request.GET.get('end_to') or '')
    draw, start, length, search = _dt_paging_params(request)

    has_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='MANUALCHALANUNAPPACCBTN',
        is_active=True
    ).exists()
    # User Setup > Access: "Manual Chalan Delete Btn Access"
    has_del_access = _manual_chalan_del_allowed(user)

    chalans = delivery_Chalan_list.objects.all()
    if filter_org:
        chalans = chalans.filter(org_id=filter_org)
    if filter_branch:
        chalans = chalans.filter(branch_id=filter_branch)
    if start_date:
        chalans = chalans.filter(create_date__gte=start_date)
    if end_date:
        chalans = chalans.filter(create_date__lte=end_date)

    records_total = chalans.count()

    if search:
        manual_match = manual_delivery_info.objects.filter(
            Q(customer_name__icontains=search) |
            Q(mobile_number__icontains=search) |
            Q(address__icontains=search)
        ).values('chalan_id')
        chalans = chalans.annotate(
            chalan_id_str=Cast('chalan_id', output_field=CharField()),
            inv_id_str=Cast('inv_id__inv_id', output_field=CharField()),
        ).filter(
            Q(chalan_id_str__icontains=search) |
            Q(inv_id_str__icontains=search) |
            Q(inv_id__inv_no__icontains=search) |
            Q(inv_id__customer_name__icontains=search) |
            Q(inv_id__mobile_number__icontains=search) |
            Q(inv_id__address__icontains=search) |
            Q(chalan_id__in=manual_match)
        )
        records_filtered = chalans.count()
    else:
        records_filtered = records_total

    page = list(_dt_page(
        chalans.select_related('inv_id', 'inv_id__branch_id').prefetch_related(
            Prefetch('chalan_id2mdeli_info', queryset=manual_delivery_info.objects.all(), to_attr='manual_info')
        ).order_by('-create_date', '-chalan_id'),
        start, length))

    # Due Bill Chalan Not Allow: kon chalan er invoice e due ache + ei user er permission nai (print atkano, list e badge)
    try:
        uniq = {}
        for c in page:
            if c.inv_id is not None and not c.is_manual_chalan:
                uniq[c.inv_id.inv_id] = c.inv_id
        blocks = due_blocks_bulk(list(uniq.values()), request.user)
    except Exception:
        traceback.print_exc()
        blocks = {}
    can_request = _due_req_allowed(request.user) if blocks else False

    # one query for "has pasting" of the whole page instead of one per row
    pasting_ids = set(pasting_delivery_dtl.objects.filter(
        chalan_id__in=[c.chalan_id for c in page]).values_list('chalan_id', flat=True))

    data = []
    for chalan in page:
        chalan_dtl_list = [{
            "customer_name": infoDtl.customer_name,
            "mobile_no": infoDtl.mobile_number,
            "address": infoDtl.address,
        } for infoDtl in getattr(chalan, 'manual_info', [])]

        inv = chalan.inv_id
        customer_name = inv.customer_name if inv and inv.customer_name else ""
        mobile = inv.mobile_number if inv and inv.mobile_number else ""
        address = inv.address if inv and inv.address else ""
        if not customer_name and chalan_dtl_list:
            customer_name = chalan_dtl_list[0].get("customer_name", "")
        if not mobile and chalan_dtl_list:
            mobile = chalan_dtl_list[0].get("mobile_no", "")
        if not address and chalan_dtl_list:
            address = chalan_dtl_list[0].get("address", "")

        data.append({
            'inv_id': inv.inv_id if inv else '',
            'chalan_id': chalan.chalan_id,
            'create_date': chalan.create_date,
            'invoice_no': (inv.inv_no or inv.inv_id) if inv else '',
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
            'has_del_access': has_del_access,
            'has_pasting': chalan.chalan_id in pasting_ids,
            'due_block': (blocks.get(inv.inv_id) if inv and not chalan.is_manual_chalan else None),
            'can_request': can_request,
        })

    return JsonResponse({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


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
    # Due Bill Chalan Not Allow: permission na thakle chalan page e dhukte dibe na (list e toastr e karon dekhabe)
    try:
        if due_chalan_block(chalan_data, chalan_data.branch_id, user):
            return redirect('/delivery_chalan_services/?due_blocked=%s' % (chalan_data.inv_no or chalan_data.inv_id))
    except Exception:
        traceback.print_exc()
    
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
        'inv_info': _chalan_invoice_info(chalan_data),
        'billingBtn_access': billingBtn_access,
        'apppenlistbtn_access': apppenlistbtn_access,
    }
   
    return render(request, 'deliver_chalan/update_delivery_chalan.html', context)


def _chalan_invoice_info(inv):
    """Chalan page er upore invoice er info: kon invoice, kobe, ke banalo, bill/due, qty, age koyta chalan."""
    info = {'inv_no': inv.inv_no or inv.inv_id, 'inv_id': inv.inv_id, 'invoice_date': inv.invoice_date,
            'created_on': inv.ss_created_on, 'created_by': '', 'order_no': inv.order_no or '', 'remarks': inv.remarks or '',
            'bill_type': 'B2B' if inv.is_b2b_clients else ('General' if inv.is_general_bill else ('Registered' if inv.is_register else 'Non-Register')),
            'is_cancel': inv.is_cancel, 'net': 0, 'paid': 0, 'due': 0, 'sold_qty': 0, 'delivered_qty': 0, 'pending_qty': 0,
            'chalan_count': 0, 'last_chalan': None}
    try:
        u = inv.ss_creator
        if u:
            info['created_by'] = u.get_full_name() or u.username
    except Exception:
        pass
    try:
        net, paid, due = invoice_dues([inv.inv_id]).get(inv.inv_id, (0, 0, 0))
        info.update(net=net, paid=paid, due=max(due, 0))
    except Exception:
        traceback.print_exc()
    try:
        sold = invoicedtl_list.objects.filter(inv_id=inv, is_return=False).aggregate(
            q=Sum(F('qty') - F('is_cancel_qty')))['q'] or 0
        done = delivery_Chalandtl_list.objects.filter(inv_id=inv).aggregate(
            q=Sum(F('deliver_qty') - Coalesce(F('is_cancel_qty'), Value(0.0), output_field=FloatField())))['q'] or 0
        info.update(sold_qty=sold, delivered_qty=done, pending_qty=max(sold - done, 0))
        chs = delivery_Chalan_list.objects.filter(inv_id=inv, is_manual_chalan=False)
        info['chalan_count'] = chs.count()
        last = chs.order_by('-create_date', '-chalan_id').values_list('create_date', flat=True).first()
        info['last_chalan'] = last
    except Exception:
        traceback.print_exc()
    return info


@login_required()
def getDeliveryChalanDataAPI(request):
    inv_id = resolve_invoice_pk(request.GET.get('inv_id'))  # inv_no or inv_id

    if not inv_id:
        return JsonResponse({'error': 'No Chalan ID provided'}, status=400)

    try:
        # Get Chalan and delivery details
        chalan_data = invoice_list.objects.get(inv_id=inv_id)
        # item-return rows are not delivered: the chalan is for the sold items only
        inv_detail_data = invoicedtl_list.objects.filter(inv_id=inv_id, is_return=False)
        delivery_detail_data = delivery_Chalandtl_list.objects.filter(inv_id=inv_id)

        store_instances = store.objects.filter(org_id=chalan_data.org_id, is_active=True)

        # Prepare main chalan data
        data = {
            'inv_id': chalan_data.inv_id,
            'inv_no': chalan_data.inv_no or str(chalan_data.inv_id),
            'org_id': chalan_data.org_id.org_id if chalan_data.org_id else '',
            'org_name': chalan_data.org_id.org_name,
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

        # Prepare item-wise deliver_qty sums
        item_deliver_qty_sum = {}
        for delivery in delivery_detail_data:
            item_id = delivery.item_id.item_id
            deliver_qty = delivery.deliver_qty
            # Sum the deliver_qty for each unique item_id
            if item_id in item_deliver_qty_sum:
                item_deliver_qty_sum[item_id] += deliver_qty
            else:
                item_deliver_qty_sum[item_id] = deliver_qty

        chalan_details = []

        # Loop over chalan detail data to prepare the response
        for detail in inv_detail_data:
            # Item Setup > "Not Allow Chalan": ei item chalan page e dekhabe na
            if detail.item_id and detail.item_id.is_not_allow_chalan:
                continue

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

            # Get the total delivered quantity for the current item_id
            total_deliver_qty = item_deliver_qty_sum.get(detail.item_id.item_id, 0)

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
                    'deliver_qty': del_detail.deliver_qty,
                    'cancel_qty': del_detail.is_cancel_qty or 0,
                    'del_chalan_date': str(del_detail.del_chalan_date) if del_detail.del_chalan_date else '',
                    'deliver_store': delivered_stores_of(del_detail) or del_detail.deliver_store.store_name,
                    'is_out_sourceing': del_detail.is_out_sourceing,
                    'is_direct_or_hold': del_detail.is_direct_or_hold,
                    'is_hold_approve': del_detail.is_hold_approve,
                    'is_extra_item': del_detail.is_extra_item
                }
                for del_detail in delivery_detail_data if del_detail.item_id.item_id == detail.item_id.item_id
            ]

            # pasting row: its components and the stores they can leave from
            # (the pasting item is never in a store: only its components leave stock, at delivery)
            row_is_pasting = is_pasting_row(detail)
            pasting_components = []
            pasting_delivered = []
            if row_is_pasting:
                _src, _comps = components_for_page(detail.item_id, detail)
                _comp_done = delivered_by_component(detail)
                for c in _comps:
                    comp = items.objects.filter(item_id=c['component_item_id']).first()
                    if comp is None:
                        continue
                    pasting_components.append({
                        'component_item_id': comp.item_id,
                        'delivered_qty': _comp_done.get(comp.item_id, 0.0),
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
                'sales_qty': detail.qty - detail.is_cancel_qty,
                'stores': stores_with_qty,
                'total_deliver_qty': total_deliver_qty,  # Add total deliver qty here
                'delivery_details': delivery_chalan_details,  # Add delivery details
                'is_pasting': row_is_pasting,
                'pasting_components': pasting_components,
                'pasting_delivered': pasting_delivered,
            })

        # Add chalan details to the response data
        data['chalan_details'] = chalan_details

        # Branch Setup / User Setup > "Due Bill Chalan Not Allow": page e agei janiye deya
        try:
            data['due_block'] = due_chalan_block(chalan_data, user=request.user)
            if data['due_block']:
                data['due_block']['can_request'] = _due_req_allowed(request.user)   # request button shudhu access thakle
        except Exception:
            data['due_block'] = None

        return JsonResponse(data)

    except delivery_Chalan_list.DoesNotExist:
        return JsonResponse({'error': 'Chalan not found'}, status=404)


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

                # Branch Setup / User Setup > "Due Bill Chalan Not Allow": due thaka invoice er chalan admin approve chara hobe na
                due_block = due_chalan_block(inv_instance, branch_instance, user=request.user)
                if due_block:
                    can_req = _due_req_allowed(request.user)
                    if can_req:   # request button er access thakle admin er kache notification jabe
                        try:
                            request_approval(inv_instance, request.user)
                        except Exception:
                            traceback.print_exc()
                    return JsonResponse({
                        'status': 'failed',
                        'success': False,
                        'due_block': True,
                        'can_request': can_req,
                        'errmsg': due_block['msg'],
                    })

                invoice = get_object_or_404(invoice_list, inv_id=inv_id)
                is_modified = invoice.is_modified_item

                # nothing to deliver (all items already delivered / every qty 0): do not create an empty chalan
                def _qty(v):
                    try:
                        return float(v or 0)
                    except (TypeError, ValueError):
                        return 0.0
                # pasting rows (page sent component lines): the components typed decide, not the
                # pasting item's own qty. A component / item with 0 just stays pending.
                pasting_stores = read_store_choices(request.POST)
                pasting_invdtls = {k[0] for k in pasting_stores}

                # Item Setup > "Not Allow Chalan": ei item gulor line deliver hobe na (page e dekhay o na)
                _blocked_items = {str(i) for i in items.objects.filter(
                    item_id__in=[x for x in request.POST.getlist('item_id[]') if x],
                    is_not_allow_chalan=True).values_list('item_id', flat=True)}
                _blocked_invdtls = {str(d) for d, it in zip(request.POST.getlist('invdtl_id[]'),
                                                           request.POST.getlist('item_id[]')) if str(it) in _blocked_items}

                def _row_qty(invdtl_key, q):
                    if str(invdtl_key) in _blocked_invdtls:
                        return 0.0
                    if str(invdtl_key) in pasting_invdtls:
                        return sum(_qty(x[1]) for k, v in pasting_stores.items() if k[0] == str(invdtl_key) for x in v)
                    return _qty(q)
                posted_invdtls = request.POST.getlist('invdtl_id[]')
                if not any(_row_qty(i, q) > 0 for i, q in zip(posted_invdtls, request.POST.getlist('delivery_qty[]'))):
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
                for _invdtl_key, _item_id, _qty in zip(posted_invdtls, request.POST.getlist('item_id[]'), deliveryQty):
                    if str(_item_id) in _blocked_items:
                        continue  # "Not Allow Chalan" item
                    if str(_invdtl_key) in pasting_invdtls:
                        continue  # pasting row: checked per component in plan_component_delivery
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

                has_pasting = False

                delivery_data = list(zip(
                    request.POST.getlist('invdtl_id[]'),
                    request.POST.getlist('item_id[]'),
                    request.POST.getlist('store_name[]'),
                    request.POST.getlist('delivery_qty[]'),
                    request.POST.getlist('out_sourceing[]'),
                    request.POST.getlist('hold_sales[]'),
                ))

                skipped = []   # "Allow Negative Stock Chalan" off: lines over stock stay pending, the rest go
                for invdtl_id, item_id, store_name, delivery_qty, out_sourceing, hold_sales in delivery_data:
                    if str(item_id) in _blocked_items:
                        continue  # Item Setup > "Not Allow Chalan"
                    item_instance = items.objects.get(item_id=item_id)
                    store_instance = store.objects.get(store_id=store_name)
                    itemdtl_instance = invoicedtl_list.objects.get(invdtl_id=invdtl_id)

                    deli_qty = float(delivery_qty or 0)
                    try:
                        with transaction.atomic():   # savepoint: only this line is undone when it is over stock
                            # pasting row from the page: delivered only as far as its components go out
                            page_pasting = (str(invdtl_id) in pasting_invdtls and is_pasting_row(itemdtl_instance)
                                            and page_sent_components(itemdtl_instance, pasting_stores))
                            if page_pasting:
                                deli_qty, comp_out = plan_component_delivery(itemdtl_instance, pasting_stores, request.user)
                                if comp_out <= 0:
                                    continue  # every component 0: the pasting item stays pending

                            if deli_qty > 0 or page_pasting:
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
                                row_pasting = consume_on_delivery(delivery_chalan, delivery_chalanDtl, deli_qty, pasting_stores, request.user, org_instance,
                                                                  only_sent=page_pasting)
                                if row_pasting:
                                    # the row shows the store its components left from (not a store of the pasting item)
                                    first = pasting_delivery_dtl.objects.filter(chanaldtl_id=delivery_chalanDtl).order_by('pasting_deli_id').first()
                                    if first and first.deliver_store_id and first.deliver_store_id != delivery_chalanDtl.deliver_store_id:
                                        delivery_Chalandtl_list.objects.filter(pk=delivery_chalanDtl.pk).update(deliver_store=first.deliver_store)
                                else:
                                    # delivered qty leaves the store (ledger line = this chalan row)
                                    sync_line(item_instance, store_instance, -deli_qty,
                                              source_type='CHALAN', source_id=delivery_chalan.chalan_id,
                                              source_line=delivery_chalanDtl.chanaldtl_id, action='DELIVERY',
                                              user=request.user, org=org_instance)

                                short = row_stock_short(delivery_chalanDtl, branch_instance)
                                if short:
                                    raise ChalanRowShort(short)
                                if row_pasting:
                                    has_pasting = True
                    except ChalanRowShort as e:
                        skipped.append(str(e))

                if request.POST.get('stock_check') == '1':   # confirmation modal: only tell which items have no stock
                    raise StockDryRun(skipped, delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan).count())
                if skipped and not delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan).exists():
                    # nothing could go: no empty chalan
                    raise ChalanStockBlocked('Stock nei, tai kono item deliver hoy nai (Allow Negative Stock Chalan off): ' + '; '.join(skipped))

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
            if skipped:
                resp['warning'] = 'Stock nei, ei item gulo deliver hoy nai (pending e thaklo): ' + '; '.join(skipped)
            return JsonResponse(resp)

        except StockDryRun as e:
            return dry_run_response(e)
        except Exception as e:
            print(f"Error: {e}")
            resp['errmsg'] = str(e)

    return JsonResponse(resp)


# @login_required()
# def saveandUpdateDeliveryChalanAPI(request):
#     resp = {'status': 'failed', 'errmsg': 'Update Failed'}

#     if request.method == 'POST':
#         data = request.POST
#         chalan_id = data.get('chalan_id')
#         inv_id = data.get('inv_id')
#         driver_id = data.get('driver_id')
#         driver_name = data.get('driver_name')
#         driver_mobile = data.get('driver_mobile')
#         chalan_out_sourceing = data.get('chalan_out_sourceing', False)
#         chalan_direct_or_hold = data.get('chalan_direct_or_hold', False)

#         # Retrieve all fields
#         chanaldtl_ids = data.getlist('chanaldtl_id[]')
#         invdtl_ids = data.getlist('invdtl_id[]')
#         item_ids = data.getlist('item_id[]')
#         store_names = data.getlist('store_name[]')
#         delivery_qtys = data.getlist('delivery_qty[]')

#         # Checkboxes
#         out_sourceings = data.getlist('out_sourceing[]')
#         hold_sales = data.getlist('hold_sales[]')

#         try:
#             list_lengths = {
#                 "chanaldtl_ids": len(chanaldtl_ids),
#                 "invdtl_ids": len(invdtl_ids),
#                 "item_ids": len(item_ids),
#                 "store_names": len(store_names),
#                 "delivery_qtys": len(delivery_qtys),
#                 "out_sourceings": len(out_sourceings),
#                 "hold_sales": len(hold_sales),
#             }
#             print("List lengths: ", list_lengths)

#             min_length = min(len(chanaldtl_ids), len(invdtl_ids), len(item_ids), 
#                              len(store_names), len(delivery_qtys), 
#                              len(out_sourceings), len(hold_sales))

#             with transaction.atomic():
#                 delivery_chalan, created = delivery_Chalan_list.objects.update_or_create(
#                     chalan_id=chalan_id,
#                     defaults={
#                         'inv_id_id': inv_id,
#                         'is_out_sourceing': chalan_out_sourceing,
#                         'is_direct_or_hold': chalan_direct_or_hold,
#                         'is_created': True,
#                         'is_update': True,
#                     }
#                 )

#                 for i in range(min_length):
#                     chanaldtl_id = chanaldtl_ids[i]
#                     invdtl_id = invdtl_ids[i]
#                     item_id = item_ids[i]
#                     store_name = store_names[i]
                    
#                     # Convert delivery_qty to a numeric type before comparison
#                     try:
#                         delivery_qty = float(delivery_qtys[i])  # Use float or int as needed
#                     except ValueError:
#                         raise ValueError(f"Invalid delivery quantity: {delivery_qtys[i]}")

#                     out_sourceing_value = 1 if (i < len(out_sourceings) and out_sourceings[i] == '1') else 0
#                     hold_sales_value = 1 if (i < len(hold_sales) and hold_sales[i] == '1') else 0

#                     if delivery_qty > 0:
#                         delivery_chalanDtl = delivery_Chalandtl_list.objects.create(
#                             del_chalan_date=timezone.now(),
#                             chalan_id=delivery_chalan,
#                             invdtl_id_id=invdtl_id,
#                             inv_id_id=inv_id,
#                             item_id_id=item_id,
#                             deliver_store_id=store_name,
#                             deliver_qty=delivery_qty,
#                             is_out_sourceing=out_sourceing_value,
#                             is_direct_or_hold=hold_sales_value,
#                             is_extra_item=True,  # Corrected is_extra_item save
#                             ss_creator=request.user,
#                             ss_modifier=request.user,
#                         )

#                         # Update or create in_stock entry
#                         item_instance = items.objects.get(item_id=item_id)
#                         store_instance = store.objects.get(store_id=store_name)

#                         # Convert delivery_qty to a numeric type, assuming it's a string
#                         try:
#                             delivery_qty = float(delivery_qty)  # Convert to float (or int if you prefer)
#                         except ValueError:
#                             raise ValueError(f"Invalid delivery quantity: {delivery_qty}")

#                         # Try to get the existing in_stock entry
#                         stock = in_stock.objects.filter(item_id=item_instance, store_id=store_instance).first()

#                         if stock:
#                             # If the in_stock entry already exists, update the stock quantity by subtracting the delivery_qty
#                             stock.stock_qty = F('stock_qty') - delivery_qty
#                             stock.save()
#                             stock.refresh_from_db()  # Ensure the correct value after update
#                         else:
#                             # If the in_stock entry does not exist, create a new one with initial stock_qty
#                             in_stock.objects.create(
#                                 item_id=item_instance,
#                                 store_id=store_instance,
#                                 stock_qty=-delivery_qty  # Subtracting since items are delivered
#                             )

#                 # Update invoice_list model if driver information is provided
#                 if driver_id or driver_name or driver_mobile:
#                     driver_instance = None
#                     if driver_id:
#                         driver_instance = get_object_or_404(drivers_list, driver_id=driver_id)

#                     invoice = get_object_or_404(invoice_list, inv_id=inv_id)
#                     is_modified = invoice.is_modified_item
#                     invoice.driver_id = driver_instance
#                     invoice.driver_name = driver_name if driver_name else invoice.driver_name
#                     invoice.driver_mobile = driver_mobile if driver_mobile else invoice.driver_mobile
#                     invoice.save()

#             resp['status'] = 'success'
#             resp['inv_id'] = inv_id
#             resp['is_modified'] = is_modified
#             resp['msg'] = 'Chalan updated successfully!'
#             return JsonResponse(resp)

#         except Exception as e:
#             print(f"Error: {e}")
#             resp['errmsg'] = str(e)

#     return JsonResponse(resp)


def _undo_chalan_dtl(chalan_dtl, user):
    """Take back one delivery line: stock returns to its store(s), then the line is deleted.
    Returns the chalan_id it belonged to."""
    net_qty = (chalan_dtl.deliver_qty or 0) - (chalan_dtl.is_cancel_qty or 0)
    chalan_id = chalan_dtl.chalan_id_id
    # pasting delivery: its components go back to their stores (the pasting item never left stock)
    if not restore_on_delete(chalan_dtl):
        # this chalan row must now have moved 0: what is still out comes back
        sync_line(chalan_dtl.item_id, chalan_dtl.deliver_store, 0,
                  source_type='CHALAN', source_id=chalan_id,
                  source_line=chalan_dtl.chanaldtl_id, action='DELETE',
                  legacy_qty=-net_qty, user=user)
    chalan_dtl.delete()
    return chalan_id


@login_required()
def deliveryChalanHistoryAPI(request):
    """Delivered List > History / Delete: every delivery of the invoice of ?chalan_id=, grouped by chalan."""
    raw = str(request.GET.get('chalan_id') or '').strip()
    if not raw.isdigit():
        return JsonResponse({'success': False, 'errmsg': 'Invalid chalan id.'})
    chalan = delivery_Chalan_list.objects.select_related('inv_id').filter(chalan_id=int(raw)).first()
    if chalan is None:
        return JsonResponse({'success': False, 'errmsg': 'Chalan paowa jayni (hoyto age delete hoye geche).'})
    if chalan.is_manual_chalan or not chalan.inv_id_id:
        return JsonResponse({'success': False, 'errmsg': 'Manual chalan er history ekhane nei.'})

    inv = chalan.inv_id
    chalans = list(delivery_Chalan_list.objects.filter(inv_id=inv, is_manual_chalan=False).order_by('create_date', 'chalan_id'))
    dtls = list(delivery_Chalandtl_list.objects.filter(chalan_id__in=chalans).select_related(
        'item_id', 'item_id__item_uom_id', 'deliver_store', 'invdtl_id').order_by('chanaldtl_id'))
    comps = defaultdict(list)
    for r in pasting_delivery_dtl.objects.filter(chanaldtl_id__in=dtls).select_related(
            'component_item_id', 'item_uom_id', 'deliver_store').order_by('pasting_deli_id'):
        net = float(r.deliver_qty or 0) - float(r.is_cancel_qty or 0)
        comps[r.chanaldtl_id_id].append({
            'item_no': r.component_item_id.item_no if r.component_item_id else '',
            'item_name': r.component_item_id.item_name if r.component_item_id else '',
            'qty': round(net, 4),
            'uom_name': r.item_uom_id.item_uom_name if r.item_uom_id else '',
            'store_name': r.deliver_store.store_name if r.deliver_store else '',
        })

    by_chalan = defaultdict(list)
    for d in dtls:
        it = d.item_id
        name = it.item_name if it else ''
        if inv.is_modified_item and d.invdtl_id and getattr(d.invdtl_id, 'item_name', None):
            name = d.invdtl_id.item_name
        by_chalan[d.chalan_id_id].append({
            'chanaldtl_id': d.chanaldtl_id,
            'invdtl_id': d.invdtl_id_id,
            'item_no': it.item_no if it else '',
            'item_name': name,
            'uom_name': it.item_uom_id.item_uom_name if it and it.item_uom_id else '',
            'store_name': d.deliver_store.store_name if d.deliver_store else '',
            'qty': round(float(d.deliver_qty or 0) - float(d.is_cancel_qty or 0), 4),
            'date': str(d.del_chalan_date) if d.del_chalan_date else '',
            'is_pasting': bool(comps.get(d.chanaldtl_id)),
            'components': comps.get(d.chanaldtl_id, []),
        })

    # due ache + permission nai: shudhu dekha jabe, delete locked
    try:
        lock_msg = _due_delete_block_msg(invoice_list.objects.select_related('branch_id').filter(inv_id=inv.inv_id).first(), request.user)
    except Exception:
        traceback.print_exc()
        lock_msg = None

    return JsonResponse({
        'success': True,
        'locked': bool(lock_msg),
        'lock_msg': lock_msg or '',
        'invoice': {
            'inv_id': inv.inv_id,
            'inv_no': getattr(inv, 'inv_no', '') or '',
            'customer_name': inv.customer_name or '',
            'mobile_number': inv.mobile_number or '',
            'address': inv.address or '',
        },
        'selected_chalan_id': chalan.chalan_id,
        'chalans': [{
            'chalan_id': c.chalan_id,
            'create_date': str(c.create_date) if c.create_date else '',
            'lines': by_chalan.get(c.chalan_id, []),
        } for c in chalans],
    })


def _due_delete_block_msg(inv, user):
    """Due thaka invoice er chalan (permission nai) delete kora jabe na: Bangla message, na hole None."""
    if inv is None:
        return None
    try:
        block = due_chalan_block(inv, inv.branch_id, user)
    except Exception:
        return None
    if not block:
        return None
    return ('এই invoice (%s) এ %s টাকা due আছে এবং আপনার Due Bill Chalan permission নেই। Admin approve না করা পর্যন্ত '
            'এই chalan delete করা যাবে না।' % (inv.inv_no or inv.inv_id, '{:,.0f}'.format(block['due'])))


@login_required()
@require_POST
def deleteDeliveryChalanAPI(request, chalan_id):
    """Delivered List > Delete: take back every delivery line of one (non manual) chalan, then drop it."""
    try:
        with transaction.atomic():
            chalan = delivery_Chalan_list.objects.select_for_update().filter(chalan_id=chalan_id).first()
            if chalan is None:
                return JsonResponse({'success': False, 'errmsg': 'Chalan paowa jayni (hoyto age delete hoye geche).'})
            if chalan.is_manual_chalan:
                return JsonResponse({'success': False, 'errmsg': 'Manual chalan ekhan theke delete hobe na.'})
            msg = _due_delete_block_msg(chalan.inv_id, request.user)
            if msg:
                return JsonResponse({'success': False, 'due_blocked': True, 'errmsg': msg})
            n = 0
            for chalan_dtl in delivery_Chalandtl_list.objects.select_for_update().filter(chalan_id=chalan):
                _undo_chalan_dtl(chalan_dtl, request.user)
                n += 1
            chalan.delete()
        save_notification_data_json()
        return JsonResponse({'success': True, 'msg': f'Chalan {chalan_id} delete hoyeche ({n} line).'})
    except Exception as e:
        return JsonResponse({'success': False, 'errmsg': f'Error occurred while deleting: {str(e)}'})


@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def deleteChalanDetailsItemsWiseAPI(request, invdtl_id):
    try:
        with transaction.atomic():
            # Get all chalan detail rows for this invoice detail
            # of=('self',): lock only the chalan detail rows. The select_related() below joins
            # nullable FKs (chalan -> invoice -> branch) and Postgres refuses FOR UPDATE on the
            # nullable side of an outer join.
            chalan_dtl_qs = delivery_Chalandtl_list.objects.select_for_update(of=('self',)).filter(invdtl_id=invdtl_id)
            # ?chanaldtl_id=..: delete only that one delivery (one chalan) of the item, not all of it
            one_id = str(request.GET.get('chanaldtl_id') or '').strip()
            if one_id:
                if not one_id.isdigit():
                    return JsonResponse({'success': False, 'errmsg': 'Invalid chalan detail id.'})
                chalan_dtl_qs = chalan_dtl_qs.filter(chanaldtl_id=int(one_id))

            if not chalan_dtl_qs.exists():
                return JsonResponse({
                    'success': False,
                    'errmsg': f'No chalan detail found for invoice detail ID {invdtl_id}.'
                })

            first = chalan_dtl_qs.select_related('chalan_id__inv_id__branch_id').first()
            msg = _due_delete_block_msg(first.chalan_id.inv_id if first and first.chalan_id else None, request.user)
            if msg:
                return JsonResponse({'success': False, 'due_blocked': True, 'errmsg': msg})

            # ?qty=..: ekta delivery line theke shudhu ei qty ferot (baki delivered thakbe).
            # qty == pura line hole niche puro line delete er path e jay.
            raw_qty = str(request.GET.get('qty') or '').strip()
            if one_id and raw_qty:
                try:
                    ret_qty = round(float(raw_qty), 4)
                except ValueError:
                    return JsonResponse({'success': False, 'errmsg': 'Qty ঠিক নেই।'})
                line = chalan_dtl_qs.first()
                net = round(float(line.deliver_qty or 0) - float(line.is_cancel_qty or 0), 4)
                if ret_qty <= 0:
                    return JsonResponse({'success': False, 'errmsg': 'Qty ০ এর বেশি দিন।'})
                if ret_qty > net + 0.0001:
                    return JsonResponse({'success': False, 'errmsg': 'এই লাইনে ডেলিভারি আছে %s, এর বেশি ফেরত দেওয়া যাবে না।' % ('{:g}'.format(net))})
                if ret_qty < net - 0.0001:
                    if pasting_delivery_dtl.objects.filter(chanaldtl_id=line).exists():
                        return JsonResponse({'success': False, 'errmsg': 'Pasting আইটেমের আংশিক qty ফেরত দেওয়া যাবে না, পুরো লাইন ডিলিট করুন।'})
                    new_net = round(net - ret_qty, 4)
                    if line.item_id_id and line.deliver_store_id:
                        # line ta ekhon new_net moved thakbe: baki ta store e ferot (stock +)
                        sync_line(line.item_id, line.deliver_store, -new_net,
                                  source_type='CHALAN', source_id=line.chalan_id_id,
                                  source_line=line.chanaldtl_id, action='PARTIAL_DELETE',
                                  legacy_qty=-net, user=request.user)
                    line.deliver_qty = round(float(line.deliver_qty or 0) - ret_qty, 4)
                    line.save(update_fields=['deliver_qty'])
                    transaction.on_commit(save_notification_data_json)
                    return JsonResponse({
                        'success': True, 'partial': True,
                        'msg': '%s qty ফেরত গেছে, লাইনে এখন %s আছে।' % ('{:g}'.format(ret_qty), '{:g}'.format(new_net)),
                    })

            chalan_id_ref = set()  # track unique chalan_id values touched

            for chalan_dtl in chalan_dtl_qs:
                chalan_id_ref.add(_undo_chalan_dtl(chalan_dtl, request.user))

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
    blocked = _due_print_block(request, id)
    if blocked is not None:
        return blocked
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
    carrying_costs = rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True) if sales else []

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
    
    context = {
        'org_list': org_list,
        'chalan_data': chalan_data,
        'mc_info': _manual_chalan_info(chalan_data),
        'billingBtn_access': billingBtn_access,
        'apprprintbtn_access': apprprintbtn_access,
    }

    return render(request, 'deliver_chalan/edit_manual_delivery_chalan.html', context)


def _manual_chalan_info(ch):
    """Manual chalan edit page er upore info: chalan no, kobe, ke banalo, status, customer, item/qty."""
    def _u(u):
        try:
            return (u.get_full_name() or u.username) if u else ''
        except Exception:
            return ''
    info = {'chalan_id': ch.chalan_id, 'create_date': ch.create_date, 'created_on': ch.ss_created_on,
            'created_by': _u(ch.ss_creator), 'is_created': ch.is_created, 'is_approved': ch.is_approved,
            'approved_by': _u(ch.is_approved_by) if ch.is_approved else '', 'approved_date': ch.is_approved_date,
            'modified_on': ch.ss_modified_on, 'modified_by': _u(ch.ss_modifier),
            'org': ch.org_id.org_name if ch.org_id_id and hasattr(ch.org_id, 'org_name') else '',
            'branch': ch.branch_id.branch_name if ch.branch_id_id and hasattr(ch.branch_id, 'branch_name') else '',
            'inv_no': '', 'customer': '', 'mobile': '', 'order_no': '', 'delivery_date': None, 'remarks': '',
            'items': 0, 'qty': 0}
    try:
        if ch.inv_id_id:
            info['inv_no'] = ch.inv_id.inv_no or ch.inv_id.inv_id
        mi = manual_delivery_info.objects.filter(chalan_id=ch).first()
        if mi:
            info.update(customer=mi.customer_name or '', mobile=mi.mobile_number or '', order_no=mi.order_no or '',
                        delivery_date=mi.delivery_date, remarks=mi.remarks or '')
        agg = delivery_Chalandtl_list.objects.filter(chalan_id=ch).aggregate(
            n=Count('chanaldtl_id'), q=Sum(F('deliver_qty') - F('is_cancel_qty')))
        info.update(items=agg['n'] or 0, qty=agg['q'] or 0)
    except Exception:
        traceback.print_exc()
    return info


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
        "cash_point_name": delivery_info.cash_point.store_name if delivery_info.cash_point else "",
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

    # Fetch all delivery item details for the given chalan_id
    delivery_itemdtl = delivery_Chalandtl_list.objects.filter(chalan_id=chalan_id)
    itemdtl_data = [
        {
            "chanaldtl_id": dtl.chanaldtl_id,
            "chalan_id": dtl.chalan_id.chalan_id if dtl.chalan_id else "",
            "item_id": dtl.item_id.item_id if dtl.item_id else "",
            "item_name": dtl.item_id.item_name if dtl.item_id else "",
            "item_no": dtl.item_id.item_no if dtl.item_id else "",
            "deliver_store_id": dtl.deliver_store.store_id if dtl.deliver_store else "",
            "deliver_store": dtl.deliver_store.store_name if dtl.deliver_store else "",
            "delivery_qty": dtl.deliver_qty,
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
            store_info = {
                "store_id": store_instance.store_id,
                "item_id": item_id,
                "store_name": store_instance.store_name,
                "store_no": store_instance.store_no,
                "org_id": store_instance.org_id.org_id if store_instance.org_id else "",
                "branch_id": store_instance.branch_id.branch_id if store_instance.branch_id else "",
                "is_active": store_instance.is_active,
                "stock_qty": stock_qty,  # Stock quantity for this store and item
            }
            stores_qty.append(store_info)

    data["stores_qty"] = stores_qty

    # Return the prepared response
    return JsonResponse({"success": True, "data": data})


# ---------------------------------------------------------------------------------------------
# Manual chalan: org / branch / cash point of the entry, resolved leniently.
# Edit page e Cash Point list ta login user er (cash point setup thakle shudhu tar branch er cash
# point). Onno branch er chalan edit korle chalan er saved cash point oi list e thake na, tai
# dropdown faka hoye jay -> cash_point post hoy na -> store.objects.get() fail -> "Failed to create
# chalan". Ekhon: posted value valid hole seta, na hole chalan er ager value, na hole user er.
def _as_id(v):
    v = str(v or '').strip()
    return int(v) if v.isdigit() else None


def _manual_chalan_scope(request, data, org_field, branch_field, chalan=None):
    user = request.user
    info = manual_delivery_info.objects.filter(chalan_id=chalan).select_related(
        'org_id', 'branch_id', 'cash_point').first() if chalan is not None else None

    branch_instance = None
    bid = _as_id(data.get(branch_field)) or _as_id(data.get('input_branchs')) or _as_id(data.get('branchs'))
    if bid:
        branch_instance = branchslist.objects.filter(branch_id=bid).first()
    if branch_instance is None and chalan is not None:
        branch_instance = chalan.branch_id or (info.branch_id if info else None)
    if branch_instance is None and getattr(user, 'branch_id', None):
        branch_instance = branchslist.objects.filter(branch_id=_pk_of(user.branch_id)).first()
    if branch_instance is None:
        raise ValueError('Branch paoa jay ni. Branch select kore abar try korun.')

    organization_instance = None
    oid = _as_id(data.get(org_field)) or _as_id(data.get('input_org')) or _as_id(data.get('org'))
    if oid:
        organization_instance = organizationlst.objects.filter(org_id=oid).first()
    if organization_instance is None:
        organization_instance = branch_instance.org_id if getattr(branch_instance, 'org_id_id', None) else None
    if organization_instance is None and chalan is not None:
        organization_instance = chalan.org_id or (info.org_id if info else None)
    if organization_instance is None and getattr(user, 'org_id', None):
        organization_instance = organizationlst.objects.filter(org_id=_pk_of(user.org_id)).first()
    if organization_instance is None:
        raise ValueError('Organization paoa jay ni. Page reload kore abar try korun.')

    cash_point_instance = None
    cid = _as_id(data.get('cash_point'))
    if cid:
        cash_point_instance = store.objects.filter(store_id=cid).first()
    if cash_point_instance is None and info is not None:
        cash_point_instance = info.cash_point   # onno branch er chalan: ager cash point e thakbe
    return organization_instance, branch_instance, cash_point_instance


def _pk_of(v):
    return getattr(v, 'pk', v)


def _check_chalan_allowed(item_instance):
    """Item Setup > "Not Allow Chalan" flag on thakle ei item chalan e jabe na."""
    if item_instance is not None and getattr(item_instance, 'is_not_allow_chalan', False):
        raise ValueError(f'{item_instance.item_name}: ei item er chalan allow na (Item Setup > Not Allow Chalan). List theke remove kore abar save korun.')


def _fail(resp, e):
    """Real reason ta page e dekhabe (page 'errmsg' pore, 'msg' na)."""
    msg = str(e) or e.__class__.__name__
    resp['status'] = 'failed'
    resp['msg'] = msg
    resp['errmsg'] = msg
    try:
        traceback.print_exc()
    except Exception:
        pass
    return resp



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
            organization_instance, branch_instance, cash_point_instance = _manual_chalan_scope(
                request, data, 'org', 'branchs')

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
                _check_chalan_allowed(item_instance)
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
        _fail(resp, e)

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
            organization_instance, branch_instance, cash_point_instance = _manual_chalan_scope(
                request, data, 'org', 'branchs')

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

            skipped = []   # "Allow Negative Stock Chalan" off: lines over stock are left out
            for item_id, store_id, delivery_qty in delivery_data:
                item_instance = items.objects.get(item_id=item_id)
                _check_chalan_allowed(item_instance)
                store_instance = store.objects.get(store_id=store_id)
                delivery_qty = float(delivery_qty)

                try:
                    with transaction.atomic():   # savepoint: only this line is undone when it is over stock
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
                            short = row_stock_short(manual_dtl, branch_instance)
                            if short:
                                raise ChalanRowShort(short)
                except ChalanRowShort as e:
                    skipped.append(str(e))

            if request.POST.get('stock_check') == '1':   # confirmation modal: only tell which items have no stock
                raise StockDryRun(skipped, delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan).count())
            if skipped and not delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan).exists():
                raise ChalanStockBlocked('Stock nei, tai kono item chalan e jay nai (Allow Negative Stock Chalan off): ' + '; '.join(skipped))
            save_notification_data_json()

            resp['status'] = 'success'
            resp['chalan_id'] = chalan_id
            if skipped:
                resp['warning'] = 'Stock nei, ei item gulo chalan e save hoy nai: ' + '; '.join(skipped)
    except StockDryRun as e:
        return dry_run_response(e)
    except Exception as e:
        _fail(resp, e)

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
            old_chalan = delivery_Chalan_list.objects.filter(chalan_id=_as_id(id_chalan_id)).first() if _as_id(id_chalan_id) else None
            organization_instance, branch_instance, cash_point_instance = _manual_chalan_scope(
                request, data, 'input_org', 'input_branchs', chalan=old_chalan)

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
                _check_chalan_allowed(item_instance)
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
        _fail(resp, e)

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
            old_chalan = delivery_Chalan_list.objects.filter(chalan_id=_as_id(id_chalan_id)).first() if _as_id(id_chalan_id) else None
            organization_instance, branch_instance, cash_point_instance = _manual_chalan_scope(
                request, data, 'input_org', 'input_branchs', chalan=old_chalan)
 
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
 
            skipped = []   # "Allow Negative Stock Chalan" off: lines over stock are left out
            for item_id, store_id, delivery_qty in delivery_data:
                item_instance = items.objects.get(item_id=item_id)
                _check_chalan_allowed(item_instance)
                store_instance = store.objects.get(store_id=store_id)
                delivery_qty = float(delivery_qty)
 
                try:
                    with transaction.atomic():   # savepoint: only this line is undone when it is over stock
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
                            short = row_stock_short(new_dtl, branch_instance)
                            if short:
                                raise ChalanRowShort(short)
                except ChalanRowShort as e:
                    skipped.append(str(e))

            if request.POST.get('stock_check') == '1':   # confirmation modal: only tell which items have no stock
                raise StockDryRun(skipped, delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan).count())
            if skipped and not delivery_Chalandtl_list.objects.filter(chalan_id=delivery_chalan).exists():
                raise ChalanStockBlocked('Stock nei, tai kono item chalan e jay nai (Allow Negative Stock Chalan off): ' + '; '.join(skipped))
            save_notification_data_json()
 
            resp['status'] = 'success'
            resp['msg'] = 'Chalan updated successfully.'
            resp['chalan_id'] = delivery_chalan.chalan_id
            if skipped:
                resp['warning'] = 'Stock nei, ei item gulo chalan e save hoy nai: ' + '; '.join(skipped)
 
    except StockDryRun as e:
        return dry_run_response(e)
    except Exception as e:
        _fail(resp, e)
 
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

            # chalan e kom pokkhe 1 ta item thakbe: shesh item X diye delete hobe na
            # (pura chalan delete korte Delivered List er Delete button)
            if delivery_Chalandtl_list.objects.filter(chalan_id=chalan_detail.chalan_id_id).exclude(
                    chanaldtl_id=chalan_detail.chanaldtl_id).count() == 0:
                return JsonResponse({'success': False, 'last_item': True,
                                     'errmsg': 'চালানে কমপক্ষে ১টি আইটেম থাকতে হবে। পুরো চালান ডিলিট করতে Delivery Chalan List > Delivered List এর Delete বাটন ব্যবহার করুন।'})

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


MANUAL_CHALAN_DEL_BTN = 'MANUALCHALANDELBTNACC'   # User Setup > Access: "Manual Chalan Delete Btn Access"


def _manual_chalan_del_allowed(user):
    """Delivered List e manual chalan er Delete button: shudhu jader ei access deya ache."""
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=MANUAL_CHALAN_DEL_BTN,
                                      is_active=True).exists()


@login_required()
@require_POST
def deleteManualChalanAPI(request, chalan_id):
    """Delivered List > Manual chalan Delete: pura manual chalan (header + sob item + manual info) delete.
    Approved chalan hole proti item er qty tar delivery store e ferot jay (stock +).
    Unapproved / draft hole stock e kichu hoy na (draft stock e hat dey ni, unapprove age e ferot diyeche)."""
    try:
        with transaction.atomic():
            chalan = delivery_Chalan_list.objects.select_for_update().filter(chalan_id=chalan_id).first()
            if chalan is None:
                return JsonResponse({'success': False, 'errmsg': 'চালান পাওয়া যায়নি (হয়তো আগেই ডিলিট হয়ে গেছে)।'})
            if not chalan.is_manual_chalan:
                return JsonResponse({'success': False, 'errmsg': 'এটি ম্যানুয়াল চালান না। ইনভয়েস চালান History/Delete থেকে ডিলিট করুন।'})
            was_approved = bool(chalan.is_approved)
            if not _manual_chalan_del_allowed(request.user):
                return JsonResponse({'success': False, 'errmsg': 'ম্যানুয়াল চালান ডিলিট করার permission আপনার নেই। User Setup > Access এ "Manual Chalan Delete Btn Access" দিন।'})

            n = 0
            for dtl in delivery_Chalandtl_list.objects.select_for_update().filter(chalan_id=chalan):
                if was_approved and dtl.item_id_id and dtl.deliver_store_id:
                    out_qty = float(dtl.deliver_qty or 0) - float(dtl.is_cancel_qty or 0)
                    sync_line(dtl.item_id, dtl.deliver_store, 0,
                              source_type='MANUAL_CHALAN', source_id=chalan.chalan_id,
                              source_line=dtl.chanaldtl_id, action='DELETE',
                              legacy_qty=-out_qty, user=request.user)
                dtl.delete()
                n += 1
            manual_delivery_info.objects.filter(chalan_id=chalan.chalan_id).delete()
            chalan.delete()

        save_notification_data_json()
        msg = f'ম্যানুয়াল চালান {chalan_id} ডিলিট হয়েছে ({n}টি আইটেম)।'
        if was_approved:
            msg += ' স্টক ডেলিভারি স্টোরে ফেরত গেছে।'
        return JsonResponse({'success': True, 'msg': msg, 'stock_returned': was_approved})
    except Exception as e:
        return JsonResponse({'success': False, 'errmsg': f'Error occurred while deleting: {str(e)}'})


# ==================================== delivery chalan ==========================================

# ---- Due Bill Chalan print guard: chalan print er niyom chalan banano r moto
def _due_print_block(request, inv_pk):
    """None: print kora jabe. Na hole response (toastr e Bangla message). Due thaka invoice er chalan shudhu tara print
    korbe jader chalan korar access ache: User Setup e "Due Bill Chalan Not Allow" on user, ba Admin approve korle,
    ba branch e rule off thakle (due_chalan_block er eki niyom)."""
    inv = invoice_list.objects.filter(inv_id=inv_pk).select_related('branch_id').first() if inv_pk else None
    if inv is None:
        return None
    try:
        block = due_chalan_block(inv, inv.branch_id, request.user)
    except Exception:
        return None
    if not block:
        return None
    msg = ('এই invoice (%s) এ %s টাকা due আছে। আপনার "Due Bill Chalan Not Allow" access নেই এবং Admin "Due Bill Chalan Approval" '
           'থেকে approve করেনি, তাই এই chalan print করতে পারবেন না।' % (inv.inv_no or inv.inv_id, '{:,.0f}'.format(block['due'])))
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'print_blocked': True, 'errmsg': msg})
    return HttpResponse('<div style="font-family:sans-serif;max-width:640px;margin:40px auto;padding:16px 20px;border:1px solid #fca5a5;'
                        'background:#fef2f2;color:#991b1b;border-radius:10px">%s</div>' % msg, status=403)


@login_required()
def deliveryChalan(request):
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id
    blocked = _due_print_block(request, id)
    if blocked is not None:
        return blocked
    org_id = request.GET.get('org_id')
    chalan_id = request.GET.get('chalan_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    sales = invoice_list.objects.filter(inv_id=id).first()
    chalan = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first()
    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name)
            
    # Include chalan info
    transaction["create_date"] = chalan.create_date
    transaction["chalan_id"] = chalan.chalan_id
    transaction["is_manual_chalan"] = chalan.is_manual_chalan

    # Retrieve all items associated with the invoice
    ItemList = delivery_Chalandtl_list.objects.filter(chalan_id=chalan).all()
    carrying_costs = rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True)

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0
    inv_carrying_cost = sum(cost.other_exps_amt for cost in carrying_costs)

    for item in ItemList:
        item.qty_cancelQty = round(item.deliver_qty - item.invdtl_id.is_cancel_qty, 2)
        
        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''
        
        grouped_items[store_name][item.item_id]['total_deliver_qty'] += item.deliver_qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += item.qty_cancelQty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in items.items():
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
def deliveryChalanModifiedItems(request):
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id
    blocked = _due_print_block(request, id)
    if blocked is not None:
        return blocked
    chalan_id = request.GET.get('chalan_id')

    sales = invoice_list.objects.filter(inv_id=id).first()
    chalan = delivery_Chalan_list.objects.filter(chalan_id=chalan_id).first()
    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name)
            
    # Include chalan info
    transaction["create_date"] = chalan.create_date
    transaction["chalan_id"] = chalan.chalan_id
    transaction["is_manual_chalan"] = chalan.is_manual_chalan

    # Retrieve all items associated with the invoice
    ItemList = delivery_Chalandtl_list.objects.filter(chalan_id=chalan).all()
    carrying_costs = rent_others_exps.objects.filter(inv_id=sales, is_carrying_cost=True)

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0
    inv_carrying_cost = sum(cost.other_exps_amt for cost in carrying_costs)

    for item in ItemList:
        item.qty_cancelQty = round(item.deliver_qty - item.invdtl_id.is_cancel_qty, 2)

        item_modify = item.inv_id.is_modified_item

        if item_modify:
            item_name = item.invdtl_id.item_name if item.invdtl_id.item_name else ''
        else:
            item_name = item.item_id.item_name if item.item_id and item.item_id.item_name else ''
        
        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item_name
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''
        
        grouped_items[store_name][item.item_id]['total_deliver_qty'] += item.deliver_qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += item.qty_cancelQty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in items.items():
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
    context.update(receipt_layouts.print_context(sales.org_id_id if sales else None, 'chalan', request.GET.get('layout')))

    return render(request, 'deliver_chalan/chalan/board_chalan_modify_item.html', context)


@login_required()
def manualDeliveryChalanReceipts(request):
    id = request.GET.get('id')
    org_id = request.GET.get('org_id')

    chalantemp = in_bill_receipts.objects.filter(org_id=org_id).first()
    template_chalan = f'deliver_chalan/chalan/{chalantemp.chalan_name}.html' if chalantemp and chalantemp.chalan_name else 'deliver_chalan/chalan/delivery_chalan.html'

    chalan_instance = delivery_Chalan_list.objects.get(chalan_id=id)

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

    # Retrieve all items associated with the invoice
    ItemList = delivery_Chalandtl_list.objects.filter(chalan_id=chalan_instance).all()

    # Grouping items by store and summing their quantities
    grouped_items = defaultdict(lambda: defaultdict(lambda: {'total_deliver_qty': 0, 'item_name': ''}))
    grand_total_qty = 0

    for item in ItemList:
        item.qty_cancelQty = round(item.deliver_qty, 2)
        
        store_name = item.deliver_store.store_name if item.deliver_store else 'Unknown Store'
        item_name = item.item_id.item_name if item.item_id else ''
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id and item.item_id.item_uom_id else ''
        
        grouped_items[store_name][item.item_id]['total_deliver_qty'] += item.deliver_qty
        grouped_items[store_name][item.item_id]['item_name'] = item_name  # Store the name for display
        grouped_items[store_name][item.item_id]['item_uom'] = item_uom
        grand_total_qty += item.qty_cancelQty

    # Prepare the context for rendering
    sl = 1
    aggregated_items = {}
    for store_name, items in grouped_items.items():
        aggregated_items[store_name] = []
        for item_id, details in items.items():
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


# ================= Due Bill Chalan Approval (Branch Setup > "Due Bill Chalan Not Allow") =================
DUE_APPR_PAGE = '/due_bill_chalan_approval/'
DUE_REQ_BTN = 'DUECHALANREQBTNACC'   # User Setup > Access: "Due Chalan Approval Request Btn Access"


def _due_req_allowed(user):
    """chalan page e "Admin ke Approval Request pathan" button: superuser, ba Access e ei button deya user."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser:
        return True
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=DUE_REQ_BTN, is_active=True).exists()


def _due_appr_allowed(user):
    """superuser, or the user has the "Due Bill Chalan Approval" page (User Setup > Access)."""
    if user.is_superuser:
        return True
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=DUE_APPR_PAGE, is_active=True).exists()


def _due_appr_orgs(user):
    if user.is_superuser:
        return organizationlst.objects.filter(is_active=True)
    if user.org_id is not None:
        return organizationlst.objects.filter(is_active=True, org_id=user.org_id)
    return organizationlst.objects.none()


@login_required()
def dueBillChalanApprovalManagerAPI(request):
    user = request.user
    if not _due_appr_allowed(user):
        return redirect('/')
    org_list = _due_appr_orgs(user)
    branch_list = branchslist.objects.filter(org_id__in=org_list, is_active=True).order_by('branch_name')
    billingBtn_access = access_list.objects.filter(
        user_id=user, feature_id__feature_page_link='BILLINGFORMACCESSBTN', is_active=True).exists()
    context = {
        'org_list': org_list,
        'branch_list': branch_list,
        'billingBtn_access': billingBtn_access,
        'apppenlistbtn_access': access_list.objects.filter(
            user_id=user, feature_id__feature_page_link='APPROPENLISTBTNACC', is_active=True).exists(),
        'user_branch_id': '' if user.is_staff or user.is_superuser else (getattr(getattr(user, 'branch_id', None), 'pk', getattr(user, 'branch_id', None)) or ''),
        'today': timezone.localdate(),
    }
    return render(request, 'deliver_chalan/due_bill_chalan_approval.html', context)


@login_required()
def dueBillChalanApprovalListAPI(request):
    user = request.user
    if not _due_appr_allowed(user):
        return JsonResponse({'status': 'failed', 'errmsg': 'আপনার এই page এর access নেই।', 'data': []}, status=403)

    org_ids = list(_due_appr_orgs(user).values_list('org_id', flat=True))
    filter_org = request.GET.get('filter_org') or ''
    filter_branch = request.GET.get('filter_branch') or ''
    status = (request.GET.get('status') or 'pending').lower()
    search = (request.GET.get('search') or '').strip()
    start_date = parse_date(request.GET.get('start_form') or '')
    end_date = parse_date(request.GET.get('end_to') or '')
    if not start_date and not end_date:
        end_date = timezone.localdate()
        start_date = end_date - timedelta(days=30)

    # "Due Bill Chalan Not Allow" branch er invoice (migrate er din theke) + user flag e atke request/approve hoyeche emon invoice
    inv_qs = invoice_list.objects.filter(org_id__in=org_ids, is_cancel=False).filter(listed_q())
    if filter_org:
        inv_qs = inv_qs.filter(org_id=filter_org)
    if filter_branch:
        inv_qs = inv_qs.filter(branch_id=filter_branch)
    if start_date:
        inv_qs = inv_qs.filter(invoice_date__gte=start_date)
    if end_date:
        inv_qs = inv_qs.filter(invoice_date__lte=end_date)
    if search:
        inv_qs = inv_qs.filter(Q(inv_no__icontains=search) | Q(customer_name__icontains=search) |
                               Q(mobile_number__icontains=search) | Q(reg_id__full_name__icontains=search) |
                               Q(reg_id__mobile_number__icontains=search))
    if status == 'approved':
        inv_qs = inv_qs.filter(inv_id2due_chalan_appr__is_approved=True)
    elif status == 'pending':
        inv_qs = inv_qs.exclude(inv_id2due_chalan_appr__is_approved=True)

    total_sq = (invoicedtl_list.objects.filter(inv_id=OuterRef('pk'), is_return=False).values('inv_id')
                .annotate(t=Sum(ExpressionWrapper(F('qty') - F('is_cancel_qty'), output_field=FloatField()))).values('t'))
    delivered_sq = (delivery_Chalandtl_list.objects.filter(inv_id=OuterRef('pk')).values('inv_id')
                    .annotate(d=Sum(ExpressionWrapper(F('deliver_qty') - F('is_cancel_qty'), output_field=FloatField()))).values('d'))
    inv_qs = inv_qs.annotate(
        total_qty=Coalesce(Subquery(total_sq, output_field=FloatField()), Value(0.0), output_field=FloatField()),
        delivered_qty=Coalesce(Subquery(delivered_sq, output_field=FloatField()), Value(0.0), output_field=FloatField()),
    )
    if status != 'approved':
        inv_qs = inv_qs.filter(total_qty__gt=F('delivered_qty'))   # chalan baki ache emon invoice

    invs = list(inv_qs.select_related('reg_id', 'branch_id', 'org_id').order_by('-invoice_date', '-inv_id')[:1500])
    dues = invoice_dues([i.inv_id for i in invs])
    apprs = {a.inv_id_id: a for a in due_chalan_approval.objects.filter(inv_id__in=[i.inv_id for i in invs])
             .select_related('approved_by', 'requested_by')}

    def _uname(u):
        if not u:
            return ''
        return (u.get_full_name() if hasattr(u, 'get_full_name') else '') or u.username

    data, sum_due = [], 0.0
    for inv in invs:
        net_bill, paid, due = dues.get(inv.inv_id, (0, 0, 0))
        appr = apprs.get(inv.inv_id)
        approved = bool(appr and appr.is_approved)
        if status == 'pending' and due <= 0:
            continue
        if status == 'all' and due <= 0 and not approved:
            continue
        has_reg = bool(inv.reg_id_id)
        sum_due += due if due > 0 else 0
        data.append({
            'inv_id': inv.inv_id,
            'inv_no': inv.inv_no or inv.inv_id,
            'invoice_date': inv.invoice_date.strftime('%d-%m-%Y') if inv.invoice_date else '',
            'customer_name': (inv.reg_id.full_name if has_reg else inv.customer_name) or '',
            'mobile': (inv.reg_id.mobile_number if has_reg else inv.mobile_number) or '',
            'branch_name': inv.branch_id.branch_name if inv.branch_id_id else '',
            'net_bill': net_bill,
            'paid': paid,
            'due': due,
            'total_qty': inv.total_qty or 0,
            'delivered_qty': inv.delivered_qty or 0,
            'is_approved': approved,
            'is_requested': bool(appr and appr.is_requested and not approved),
            'requested_by': _uname(appr.requested_by) if appr and appr.is_requested else '',
            'requested_on': timezone.localtime(appr.requested_on).strftime('%d-%m-%Y %I:%M %p') if appr and appr.requested_on else '',
            'approved_by': _uname(appr.approved_by) if approved else '',
            'approved_on': timezone.localtime(appr.approved_on).strftime('%d-%m-%Y %I:%M %p') if approved and appr.approved_on else '',
            'remarks': (appr.remarks if appr else '') or '',
        })
    # chalan chawa hoyeche (request) gulo upore
    if status != 'approved':
        data.sort(key=lambda r: (not r['is_requested'],), reverse=False)
    return JsonResponse({
        'status': 'success',
        'data': data,
        'summary': {
            'count': len(data),
            'requested': sum(1 for r in data if r['is_requested']),
            'approved': sum(1 for r in data if r['is_approved']),
            'due': round(sum_due, 0),
        },
        'capped': len(invs) >= 1500,
    })


@login_required()
@require_POST
def dueBillChalanApproveAPI(request):
    user = request.user
    if not _due_appr_allowed(user):
        return JsonResponse({'status': 'failed', 'errmsg': 'আপনার approve করার access নেই।'}, status=403)
    inv_id = resolve_invoice_pk(request.POST.get('inv_id'))
    action = (request.POST.get('action') or 'approve').lower()
    remarks = request.POST.get('remarks') or ''
    org_ids = set(_due_appr_orgs(user).values_list('org_id', flat=True))
    try:
        with transaction.atomic():
            inv = invoice_list.objects.select_for_update().get(inv_id=inv_id)
            if inv.org_id_id not in org_ids:
                return JsonResponse({'status': 'failed', 'errmsg': 'এই invoice আপনার organization এর না।'})
            row = set_approval(inv, user, approve=(action == 'approve'), remarks=remarks)
    except invoice_list.DoesNotExist:
        return JsonResponse({'status': 'failed', 'errmsg': 'Invoice পাওয়া যায়নি।'})
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'failed', 'errmsg': str(e)})
    bust_due_alerts(inv.org_id_id)
    try:
        save_notification_data_json()
    except Exception:
        pass
    return JsonResponse({
        'status': 'success',
        'is_approved': row.is_approved,
        'msg': ('Invoice %s এর chalan approve হয়েছে।' if row.is_approved else 'Invoice %s এর approval তুলে নেওয়া হয়েছে।') % (inv.inv_no or inv.inv_id),
    })


@login_required()
def dueBillChalanInvoiceItemsAPI(request):
    """Due Bill Chalan Approval > View: invoice er sob item, koto delivery hoyeche / baki, ar kon kon chalan hoyeche."""
    user = request.user
    inv_id = request.GET.get('inv_id')
    # approval page er user: tar org gulo; chalan list er onno user: shudhu nijer org er invoice
    if _due_appr_allowed(user):
        org_ids = list(_due_appr_orgs(user).values_list('org_id', flat=True))
    else:
        org_ids = [user.org_id] if getattr(user, 'org_id', None) else []
    inv = invoice_list.objects.filter(inv_id=inv_id, org_id__in=org_ids).select_related('reg_id', 'branch_id').first() \
        if str(inv_id or '').isdigit() else None
    if inv is None:
        return JsonResponse({'status': 'failed', 'errmsg': 'Invoice পাওয়া যায়নি।'}, status=404)

    delivered = defaultdict(float)
    for d in delivery_Chalandtl_list.objects.filter(inv_id=inv).values('invdtl_id', 'deliver_qty', 'is_cancel_qty'):
        delivered[d['invdtl_id']] += float(d['deliver_qty'] or 0) - float(d['is_cancel_qty'] or 0)

    def n(v):
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0

    items_out, tot = [], dict(qty=0.0, cancel=0.0, net=0.0, delivered=0.0, left=0.0, amount=0.0)
    for d in (invoicedtl_list.objects.filter(inv_id=inv).select_related('item_id', 'store_id', 'item_uom_id')
              .order_by('invdtl_id')):
        qty, cq = n(d.qty), n(d.is_cancel_qty)
        net = qty - cq
        dis = (n(d.item_w_dis) / qty * net) if qty else 0
        amount = n(d.sales_rate) * net - dis
        dq = 0.0 if d.is_return else delivered.get(d.invdtl_id, 0.0)
        left = 0.0 if d.is_return else max(net - dq, 0.0)
        u_ = d.item_uom_id if d.item_uom_id_id else None
        uom = (getattr(u_, 'item_uom_name', None) or getattr(u_, 'uom_name', None) or getattr(u_, 'uom_short_name', None) or '') if u_ else ''
        items_out.append(dict(
            item_no=(d.item_id.item_no if d.item_id_id and d.item_id else '') or '',
            item_name=d.item_name or (d.item_id.item_name if d.item_id_id and d.item_id else '') or '',
            store=(d.store_id.store_name if d.store_id_id and d.store_id else '') or '',
            uom=uom or '', qty=round(qty, 2), cancel=round(cq, 2), net=round(net, 2), rate=round(n(d.sales_rate), 2),
            amount=round(amount, 2), delivered=round(dq, 2), left=round(left, 2), is_return=bool(d.is_return),
        ))
        if not d.is_return:
            for k, v in (('qty', qty), ('cancel', cq), ('net', net), ('delivered', dq), ('left', left), ('amount', amount)):
                tot[k] += v
    tot = {k: round(v, 2) for k, v in tot.items()}

    chalans = []
    for c in (delivery_Chalan_list.objects.filter(inv_id=inv).select_related('ss_creator').order_by('create_date', 'chalan_id')):
        q = sum(n(x['deliver_qty']) - n(x['is_cancel_qty']) for x in
                delivery_Chalandtl_list.objects.filter(chalan_id=c).values('deliver_qty', 'is_cancel_qty'))
        u = c.ss_creator
        chalans.append(dict(chalan_id=c.chalan_id, date=c.create_date.strftime('%d-%m-%Y') if c.create_date else '',
                            qty=round(q, 2), by=((u.get_full_name() or u.username) if u else '')))

    net_bill, paid, due = invoice_dues([inv.inv_id]).get(inv.inv_id, (0, 0, 0))
    has_reg = bool(inv.reg_id_id)
    return JsonResponse({
        'status': 'success',
        'invoice': dict(inv_id=inv.inv_id, inv_no=inv.inv_no or inv.inv_id,
                        date=inv.invoice_date.strftime('%d-%m-%Y') if inv.invoice_date else '',
                        branch=inv.branch_id.branch_name if inv.branch_id_id else '',
                        customer=(inv.reg_id.full_name if has_reg else inv.customer_name) or '',
                        mobile=(inv.reg_id.mobile_number if has_reg else inv.mobile_number) or '',
                        address=inv.address or '', net_bill=net_bill, paid=paid, due=due),
        'items': items_out, 'total': tot, 'chalans': chalans,
    })


@login_required()
@require_POST
def dueChalanRequestAPI(request):
    """Chalan page: due thakay chalan atke gele user nije admin er kache "Due Bill Chalan Approval" request pathay.
    Admin dekhe: Due Bill Chalan Approval list e upore lal "Chalan Request", Chalan Requests tile, billing button / bell er count."""
    user = request.user
    if not _due_req_allowed(user):
        return JsonResponse({'status': 'failed', 'errmsg': 'আপনার Due Chalan approval request পাঠানোর access নেই। User Setup > Access থেকে access নিন।'}, status=403)
    inv = invoice_list.objects.filter(inv_id=resolve_invoice_pk(request.POST.get('inv_id')) or 0).select_related('branch_id').first()
    if inv is None:
        return JsonResponse({'status': 'failed', 'errmsg': 'Invoice পাওয়া যায়নি।'}, status=404)
    if user.org_id is not None and not user.is_superuser and str(inv.org_id_id) != str(user.org_id):
        return JsonResponse({'status': 'failed', 'errmsg': 'এই invoice আপনার organization এর না।'}, status=403)
    block = due_chalan_block(inv, inv.branch_id, user)
    if not block:
        return JsonResponse({'status': 'success', 'not_needed': True,
                             'msg': 'এই invoice এর chalan এখন করা যাবে, request লাগবে না।'})
    try:
        row = request_approval(inv, user, request.POST.get('note'))
    except Exception as e:
        traceback.print_exc()
        return JsonResponse({'status': 'failed', 'errmsg': str(e)}, status=500)
    return JsonResponse({
        'status': 'success',
        'msg': 'Admin এর কাছে approval request পাঠানো হয়েছে। Approve হলে এই invoice এর chalan করতে পারবেন।',
        'requested_on': timezone.localtime(row.requested_on).strftime('%d-%m-%Y %I:%M %p') if row.requested_on else '',
        'requested_by': (user.get_full_name() or user.username),
    })
