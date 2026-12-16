import json
from django.forms import ValidationError
from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, ExpressionWrapper, F, FloatField, Sum, Count, IntegerField, Value, Prefetch
from django.core.paginator import Paginator
from django.db.models.functions import Coalesce
from django.core.cache import cache
from django.views.decorators.http import require_POST
from collections import defaultdict
from django.db.models import FloatField
from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET
from django.urls import reverse
from G_R_N_with_without.models import without_GRNdtl
from deliver_chalan.models import delivery_Chalandtl_list
from item_pos.models import invoicedtl_list
from local_purchase.models import local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receivedtl
from opening_stock.models import opening_stockdtl
from stock_reconciliation.models import item_reconciliationdtl
from store_setup.models import store
from item_setup.models import items, item_supplierdtl
from po_return.models import po_return_details
from organizations.models import organizationlst
from store_transfers.models import stock_transfer_listdtl
from supplier_setup.models import suppliers
from user_setup.models import access_list
from without_G_R_N_return.models import grn_return_details
from stock_list.models import in_stock, stock_lists
from django.contrib.auth import get_user_model
User = get_user_model()

@login_required
def stockListManagerAPI(request):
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

    return render(request, 'stock_list/stock_list.html', context)

# Item wise stock list
@login_required
def getItemWiseStockAPI(request):
    """
    API to return item-wise stock for a selected store or all countable stores.
    If store_id == '1', sums across all countable stores.
    Otherwise, shows stock for the selected countable store only.
    """
    selected_store_id = request.GET.get('store_id')
    supplier_id = request.GET.get('supplier_id')   # 🔴 CHANGE 1
    org_id = request.GET.get('org_id')
    search_query = request.GET.get('search', '').strip()
    page = int(request.GET.get('page', 1))
    limit = int(request.GET.get('limit', 10))

    if not selected_store_id:
        return JsonResponse({
            'data': [],
            'total_items': 0,
            'page': 1,
            'limit': limit
        })

    start = (page - 1) * limit
    end = start + limit

    try:
        
        org_instance = organizationlst.objects.filter(
            is_active=True, org_id=org_id
        ).first()

        store_instance = None

        if selected_store_id != '1':

            store_instance = store.objects.filter(
                store_id=selected_store_id,
                is_not_countable=False
            ).first()

            if not store_instance:
                return JsonResponse({
                    'data': [],
                    'total_items': 0,
                    'page': 1,
                    'limit': limit
                })

        # 🔴 CHANGE 2 (supplier filter related)
        item_queryset = items.objects.filter(is_active=True, org_id=org_instance)

        if supplier_id and supplier_id != '1':
            item_queryset = item_queryset.filter(
                item_supplierdtl__supplier_id=supplier_id
            )

        # 🔎 Search filter
        if search_query:
            item_queryset = item_queryset.filter(
                Q(item_name__icontains=search_query) |
                Q(item_no__icontains=search_query)
            )

        item_ids = list(item_queryset.values_list('item_id', flat=True))

        # 📦 Stock aggregation
        if selected_store_id == '1':

            stock_data = in_stock.objects.filter(
                store_id__is_not_countable=False,
                item_id__in=item_ids
            ).values('item_id').annotate(
                total_stock_qty=Sum('stock_qty')
            )

        else:

            stock_data = in_stock.objects.filter(
                store_id=store_instance,
                item_id__in=item_ids
            ).values('item_id').annotate(
                total_stock_qty=Sum('stock_qty')
            )

        stock_dict = {
            s['item_id']: s['total_stock_qty']
            for s in stock_data
        }

        item_queryset = item_queryset.filter(
            item_id__in=stock_dict.keys()
        ).distinct()   # 🔴 CHANGE 3 (duplicate prevent)

        total_items = item_queryset.count()

        item_queryset = item_queryset.select_related(
            'type_id',
            'item_uom_id'
        ).prefetch_related(
            'item_supplierdtl_set',
            'item_supplierdtl_set__supplier_id'
        )[start:end]

        data = []

        for item in item_queryset:

            supplier_name = None
            supplier = item.item_supplierdtl_set.first()

            if supplier and supplier.supplier_id:
                supplier_name = supplier.supplier_id.supplier_name

            data.append({
                'item_no': item.item_no,
                'item_name': item.item_name,
                'item_type_name': item.type_id.type_name if item.type_id else "Unknown",
                'item_uom': item.item_uom_id.item_uom_name if item.item_uom_id else "Unknown",
                'item_Supplier': supplier_name,
                'item_p_price': item.purchase_price,
                'item_s_price': item.sales_price,
                'total_stockQty': stock_dict.get(item.item_id, 0),
            })

        return JsonResponse({
            'data': data,
            'total_items': total_items,
            'page': page,
            'limit': limit
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required
def stockReportManagerAPI(request, store_id=None):
    org_id = request.GET.get('org_id')
    supplier_id = request.GET.get('supplier_id')  # 🔴 CHANGE 1 (new parameter)

    try:
        selected_store_id = int(store_id) if store_id else 1

        # Organization info
        org_data = organizationlst.objects.filter(
            is_active=True, org_id=org_id
        ).values(
            'org_name', 'address', 'email', 'website', 'phone', 'hotline', 'fax'
        ).first()

        if not org_data:
            return JsonResponse({'error': 'Organization not found'}, status=404)
        
        org_instance = organizationlst.objects.filter(
            is_active=True, org_id=org_id
        ).first()

        # Store info
        store_instance = None
        store_name = "All Store"

        if selected_store_id != 1:

            store_instance = store.objects.filter(
                store_id=selected_store_id,
                is_not_countable=False
            ).first()

            if not store_instance:
                return JsonResponse({'data': [], 'total_items': 0})

            store_name = store_instance.store_name

        # 🔴 CHANGE 2 (supplier filter)
        item_queryset = items.objects.filter(
            is_active=True, org_id=org_instance
        )

        if supplier_id and supplier_id != "1":
            item_queryset = item_queryset.filter(
                item_supplierdtl__supplier_id=supplier_id
            )

        item_queryset = item_queryset.select_related(
            'type_id',
            'item_uom_id'
        ).prefetch_related(
            'item_supplierdtl_set',
            'item_supplierdtl_set__supplier_id'
        ).distinct()   # 🔴 CHANGE 3 (prevent duplicate item)

        item_ids = list(item_queryset.values_list('item_id', flat=True))

        # Stock aggregation
        if selected_store_id == 1:

            stock_data = in_stock.objects.filter(
                store_id__is_not_countable=False,
                item_id__in=item_ids
            ).values('item_id').annotate(
                total_stock_qty=Sum('stock_qty')
            )

            stock_dict = {
                s['item_id']: s['total_stock_qty']
                for s in stock_data
            }

        else:

            stock_data = in_stock.objects.filter(
                store_id=store_instance,
                item_id__in=item_ids
            ).values('item_id', 'stock_qty')

            stock_dict = {
                s['item_id']: s.get('stock_qty', 0)
                for s in stock_data
            }

        # Filter items having stock
        item_queryset = item_queryset.filter(
            item_id__in=stock_dict.keys()
        )

        serialized_data = []

        for item in item_queryset:

            supplier_name = None

            supplier_dtl = item.item_supplierdtl_set.first()

            if supplier_dtl and supplier_dtl.supplier_id:
                supplier_name = supplier_dtl.supplier_id.supplier_name

            serialized_data.append({
                'item_no': item.item_no,
                'item_name': item.item_name,
                'item_type_name': item.type_id.type_name if item.type_id else "Unknown",
                'item_uom': item.item_uom_id.item_uom_name if item.item_uom_id else "Unknown",
                'item_supplier': supplier_name,
                'item_p_price': item.purchase_price or "N/A",
                'item_s_price': item.sales_price or "N/A",
                'total_stockQty': stock_dict.get(item.item_id, 0),
            })

        context = {
            'data': serialized_data,
            'total_items': len(serialized_data),
            'org_name': org_data['org_name'],
            'address': org_data['address'],
            'email': org_data['email'],
            'website': org_data['website'],
            'phone': org_data['phone'],
            'hotline': org_data['hotline'],
            'fax': org_data['fax'],
            'store_name': store_name,
        }

        return render(request, 'stock_list/stock_report.html', context)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# ===================================================================================================
# Item wise stock report views here
# ===================================================================================================
@login_required()
def itemWiseStockReportView(request):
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

    return render(request, 'stock_list/item_wise_stockdtls.html', context)


@login_required
@require_GET
def getItemWiseOpeningStockDataDetails(request):
    item_id         = request.GET.get('item_id')
    from_date       = request.GET.get('from_date')
    to_date         = request.GET.get('to_date')
    store_id_filter = request.GET.get('store_name')   # "1" = All Store

    if not item_id:
        return JsonResponse({'status': False, 'message': 'Item missing'})

    # ── helpers ────────────────────────────────────────────────────────────────
    def apply_date_filter(qs, date_field):
        if from_date:
            qs = qs.filter(**{f"{date_field}__gte": from_date})
        if to_date:
            qs = qs.filter(**{f"{date_field}__lte": to_date})
        return qs

    def apply_store_filter(qs, store_field='store_id_id'):
        if store_id_filter and store_id_filter != '1':
            qs = qs.filter(**{store_field: store_id_filter})
        return qs

    # ── response skeleton ──────────────────────────────────────────────────────
    response_data = {
        'opening_stock':            {},
        'without_grn':              {},
        'recon_add':                {},
        'recon_sub':                {},
        'manual_ret_rec':           {},
        'delivery_chalan':          {},
        'manual_delivery_chalan':   {},
        'local_Purchase':           {},
        'local_Purchase_return':    {},
        'grn_return':               {},
        'stock_transfer_in':        {},   # ✅ to_store  → PLUS
        'stock_transfer_out':       {},   # ✅ from_store → MINUS
        'in_stock':                 {}
    }

    opening_total               = 0
    without_grn_total           = 0
    recon_add_total             = 0
    recon_sub_total             = 0
    manual_ret_rec_total        = 0
    delivery_total              = 0
    manual_delivery_total       = 0
    local_Purchase_total        = 0
    local_Purchase_return_total = 0
    grn_return_total            = 0
    stock_transfer_in_total     = 0   # ✅
    stock_transfer_out_total    = 0   # ✅

    # ==========================================================
    # 1️⃣  OPENING STOCK
    # ==========================================================
    opening_qs = opening_stockdtl.objects.filter(
        item_id_id=item_id, is_approved=True
    ).select_related('store_id', 'item_id')
    opening_qs = apply_store_filter(opening_qs)
    opening_qs = apply_date_filter(opening_qs, 'approved_date')

    for row in opening_qs:
        qty      = row.op_item_qty or 0
        store_id = row.store_id_id
        response_data['opening_stock'].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data['opening_stock'][store_id]['total_qty'] += qty
        opening_total += qty
        response_data['opening_stock'][store_id]['items'].append({
            'date': row.approved_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 2️⃣  WITHOUT GRN
    # ==========================================================
    without_grn_qs = without_GRNdtl.objects.filter(
        item_id_id=item_id, is_approved=True
    ).select_related('store_id', 'item_id')
    without_grn_qs = apply_store_filter(without_grn_qs)
    without_grn_qs = apply_date_filter(without_grn_qs, 'approved_date')

    for row in without_grn_qs:
        qty      = (row.wo_grn_qty or 0) + (row.bonus_qty or 0)
        store_id = row.store_id_id
        response_data['without_grn'].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data['without_grn'][store_id]['total_qty'] += qty
        without_grn_total += qty
        response_data['without_grn'][store_id]['items'].append({
            'date': row.approved_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 3️⃣  RECONCILIATION
    # ==========================================================
    recon_qs = item_reconciliationdtl.objects.filter(
        item_id_id=item_id, is_approved=True
    ).select_related('store_id', 'item_id', 'recon_id')
    recon_qs = apply_store_filter(recon_qs)
    recon_qs = apply_date_filter(recon_qs, 'approved_date')

    for row in recon_qs:
        qty      = row.recon_qty or 0
        store_id = row.store_id_id
        line_type = row.recon_type or (row.recon_id.recon_type if row.recon_id else None)
        if line_type == 1:
            target = 'recon_add';  recon_add_total += qty
        else:
            target = 'recon_sub';  recon_sub_total += qty

        response_data[target].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data[target][store_id]['total_qty'] += qty
        response_data[target][store_id]['items'].append({
            'date': row.approved_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 4️⃣  MANUAL RETURN RECEIVE
    # ==========================================================
    manual_ret_qs = manual_return_receivedtl.objects.filter(
        item_id_id=item_id, is_approved=True
    ).select_related('store_id', 'item_id')
    manual_ret_qs = apply_store_filter(manual_ret_qs)
    manual_ret_qs = apply_date_filter(manual_ret_qs, 'approved_date')

    for row in manual_ret_qs:
        qty      = row.manu_ret_rec_qty or 0
        store_id = row.store_id_id
        response_data['manual_ret_rec'].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data['manual_ret_rec'][store_id]['total_qty'] += qty
        manual_ret_rec_total += qty
        response_data['manual_ret_rec'][store_id]['items'].append({
            'date': row.approved_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 5️⃣  DELIVERY CHALAN (AUTO + MANUAL)
    # ==========================================================
    chalan_qs = delivery_Chalandtl_list.objects.filter(
        item_id_id=item_id
    ).select_related('deliver_store', 'item_id', 'chalan_id')
    chalan_qs = apply_store_filter(chalan_qs, store_field='deliver_store_id')
    chalan_qs = apply_date_filter(chalan_qs, 'del_chalan_date')

    for row in chalan_qs:
        qty = (row.deliver_qty or 0) - (row.is_cancel_qty or 0)
        if qty <= 0:
            continue
        store_id  = row.deliver_store_id
        is_manual = row.chalan_id.is_manual_chalan
        target    = 'manual_delivery_chalan' if is_manual else 'delivery_chalan'

        response_data[target].setdefault(store_id, {
            'store_name': row.deliver_store.store_name, 'total_qty': 0, 'items': []
        })
        response_data[target][store_id]['total_qty'] += qty
        if is_manual: manual_delivery_total += qty
        else:         delivery_total        += qty

        response_data[target][store_id]['items'].append({
            'date': row.del_chalan_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 6️⃣  LOCAL PURCHASE
    # ==========================================================
    lp_qs = local_purchasedtl.objects.filter(
        item_id_id=item_id, is_approved=True
    ).select_related('store_id', 'item_id')
    lp_qs = apply_store_filter(lp_qs)
    lp_qs = apply_date_filter(lp_qs, 'approved_date')

    for row in lp_qs:
        qty      = row.lp_rec_qty or 0
        store_id = row.store_id_id
        response_data['local_Purchase'].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data['local_Purchase'][store_id]['total_qty'] += qty
        local_Purchase_total += qty
        response_data['local_Purchase'][store_id]['items'].append({
            'date': row.approved_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 7️⃣  LOCAL PURCHASE RETURN
    # ==========================================================
    lp_ret_qs = lp_return_details.objects.filter(
        item_id_id=item_id
    ).select_related('store_id', 'item_id')
    lp_ret_qs = apply_store_filter(lp_ret_qs)
    lp_ret_qs = apply_date_filter(lp_ret_qs, 'returned_date')

    for row in lp_ret_qs:
        qty      = (row.lp_return_qty or 0) - (row.is_cancel_qty or 0)
        store_id = row.store_id_id
        response_data['local_Purchase_return'].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data['local_Purchase_return'][store_id]['total_qty'] += qty
        local_Purchase_return_total += qty
        response_data['local_Purchase_return'][store_id]['items'].append({
            'date': row.returned_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # 7.1  GRN RETURN
    # ==========================================================
    grn_ret_qs = grn_return_details.objects.filter(
        item_id_id=item_id
    ).select_related('store_id', 'item_id')
    grn_ret_qs = apply_store_filter(grn_ret_qs)
    grn_ret_qs = apply_date_filter(grn_ret_qs, 'returned_date')

    for row in grn_ret_qs:
        qty      = (row.return_qty or 0) - (row.is_cancel_qty or 0)
        store_id = row.store_id_id
        response_data['grn_return'].setdefault(store_id, {
            'store_name': row.store_id.store_name, 'total_qty': 0, 'items': []
        })
        response_data['grn_return'][store_id]['total_qty'] += qty
        grn_return_total += qty
        response_data['grn_return'][store_id]['items'].append({
            'date': row.returned_date, 'qty': qty, 'item_name': row.item_id.item_name
        })

    # ==========================================================
    # ✅ 8️⃣  STOCK TRANSFER IN  (to_store → PLUS)
    # ==========================================================
    transfer_in_qs = stock_transfer_listdtl.objects.filter(
        item_id_id=item_id,
        stock_trans_id__is_approved=True
    ).select_related('to_store', 'from_store', 'item_id', 'stock_trans_id')
    
    # Store filter: item received at to_store
    transfer_in_qs = apply_store_filter(transfer_in_qs, store_field='to_store_id')
    transfer_in_qs = apply_date_filter(transfer_in_qs, 'approved_date')

    for row in transfer_in_qs:
        qty      = row.transfer_qty or 0
        store_id = row.to_store_id

        response_data['stock_transfer_in'].setdefault(store_id, {
            'store_name':  row.to_store.store_name,
            'total_qty':   0,
            'items':       []
        })
        response_data['stock_transfer_in'][store_id]['total_qty'] += qty
        stock_transfer_in_total += qty
        response_data['stock_transfer_in'][store_id]['items'].append({
            'date':             row.approved_date,
            'qty':              qty,
            'item_name':        row.item_id.item_name,
            'from_store_name':  row.from_store.store_name,   # extra context
            'trans_no':         row.stock_trans_id.stock_trans_no
        })

    # ==========================================================
    # ✅ 9️⃣  STOCK TRANSFER OUT  (from_store → MINUS)
    # ==========================================================
    transfer_out_qs = stock_transfer_listdtl.objects.filter(
        item_id_id=item_id,
        stock_trans_id__is_approved=True
    ).select_related('to_store', 'from_store', 'item_id', 'stock_trans_id')

    # Store filter: item sent from from_store
    transfer_out_qs = apply_store_filter(transfer_out_qs, store_field='from_store_id')
    transfer_out_qs = apply_date_filter(transfer_out_qs, 'approved_date')

    for row in transfer_out_qs:
        qty      = row.transfer_qty or 0
        store_id = row.from_store_id

        response_data['stock_transfer_out'].setdefault(store_id, {
            'store_name':  row.from_store.store_name,
            'total_qty':   0,
            'items':       []
        })
        response_data['stock_transfer_out'][store_id]['total_qty'] += qty
        stock_transfer_out_total += qty
        response_data['stock_transfer_out'][store_id]['items'].append({
            'date':           row.approved_date,
            'qty':            qty,
            'item_name':      row.item_id.item_name,
            'to_store_name':  row.to_store.store_name,   # extra context
            'trans_no':       row.stock_trans_id.stock_trans_no
        })

    # ==========================================================
    # 🔟  IN STOCK  (current snapshot — no date filter)
    # ==========================================================
    in_stock_qs = in_stock.objects.filter(
        item_id_id=item_id
    ).select_related('store_id')
    in_stock_qs = apply_store_filter(in_stock_qs)

    grand_in_stock = 0
    for row in in_stock_qs:
        qty      = row.stock_qty or 0
        store_id = row.store_id_id
        response_data['in_stock'][store_id] = {
            'store_name': row.store_id.store_name,
            'total_qty':  qty
        }
        grand_in_stock += qty

    # ==========================================================
    # FINAL CALCULATION
    # ==========================================================
    grand_total_stock = (
        opening_total
        + without_grn_total
        + recon_add_total
        + manual_ret_rec_total
        + local_Purchase_total
        + stock_transfer_in_total     # ✅ PLUS
        - recon_sub_total
        - delivery_total
        - manual_delivery_total
        - local_Purchase_return_total
        - grn_return_total
        - stock_transfer_out_total    # ✅ MINUS
    )

    diff_qty = grand_total_stock - grand_in_stock

    return JsonResponse({
        'status': True,
        'filters_applied': {
            'from_date': from_date,
            'to_date':   to_date,
            'store':     store_id_filter,
        },
        'totals': {
            'opening':                opening_total,
            'without_grn':            without_grn_total,
            'recon_add':              recon_add_total,
            'recon_sub':              recon_sub_total,
            'manual_ret_rec':         manual_ret_rec_total,
            'local_Purchase':         local_Purchase_total,
            'local_Purchase_return':  local_Purchase_return_total,
            'grn_return':             grn_return_total,
            'delivery':               delivery_total,
            'manual_delivery':        manual_delivery_total,
            'stock_transfer_in':      stock_transfer_in_total,    # ✅ PLUS
            'stock_transfer_out':     stock_transfer_out_total,   # ✅ MINUS
            'grand_stock':            grand_total_stock,
            'grand_in_stock':         grand_in_stock,
            'difference':             diff_qty
        },
        'data': response_data
    })