import json
from django.forms import ValidationError
from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from decimal import Decimal
from django.db.models import Q, ExpressionWrapper, F, FloatField, Sum, Count, IntegerField, Value, Prefetch
from django.core.paginator import Paginator
from django.db.models.functions import Coalesce
from django.core.cache import cache
from django.views.decorators.http import require_POST
from collections import defaultdict, OrderedDict
from django.db.models import FloatField
from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET
from django.urls import reverse
from G_R_N_with_without.models import without_GRN, without_GRNdtl
from deliver_chalan.models import delivery_Chalandtl_list
from hrm.models import employeesalary
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from local_purchase.models import local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receivedtl
from opening_stock.models import opening_stockdtl
from po_receive.models import po_receive_details
from po_return_receive.models import po_return_received_details
from purchase_order.models import purchase_order_list, purchase_orderdtls
from stock_reconciliation.models import item_reconciliationdtl
from store_setup.models import store
from item_setup.models import items, item_supplierdtl
from po_return.models import po_return_details
from organizations.models import branchslist, organizationlst
from supplier_setup.models import suppliers
from user_setup.models import access_list
from without_G_R_N_return.models import grn_return_details
from stock_list.models import in_stock, stock_lists
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required
def fixedAssetReportManagerAPI(request):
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

    return render(request, 'fixed_asset/fixed_asset.html', context)


@login_required
def fixedAssetReportDtlsViewManagerAPI(request, store_id=None):

    org_id = request.GET.get('org_id')
    supplier_id = request.GET.get('supplier_id')

    try:

        selected_store_id = int(store_id) if store_id else 1

        # 🔴 FIX 1: Organization info
        org_data = organizationlst.objects.filter(
            is_active=True,
            org_id=org_id
        ).values(
            'org_name', 'address', 'email', 'website',
            'phone', 'hotline', 'fax'
        ).first()

        if not org_data:
            return JsonResponse({'error': 'Organization not found'}, status=404)

        org_instance = organizationlst.objects.filter(
            is_active=True,
            org_id=org_id
        ).first()

        # 🔴 FIX 2: Store Info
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

        # 🔴 FIX 3: Item Query
        item_queryset = items.objects.filter(
            is_active=True,
            org_id=org_instance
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
        ).distinct()

        item_ids = list(item_queryset.values_list('item_id', flat=True))

        # 🔴 FIX 4: Opening Stock Aggregation
        opening_stock_data = opening_stockdtl.objects.filter(
            item_id__in=item_ids,
            is_approved=True
        ).values('item_id').annotate(

            opening_stockQty=Coalesce(
                Sum('op_item_qty', output_field=FloatField()),
                0.0   # 🔴 FIX (float instead of int)
            ),

            opening_stock_price=Coalesce(
                Sum('unit_price', output_field=FloatField()),
                0.0   # 🔴 FIX
            ),

            Total_op_asset=Coalesce(
                Sum(
                    ExpressionWrapper(
                        F('op_item_qty') * F('unit_price'),
                        output_field=FloatField()
                    )
                ),
                0.0   # 🔴 FIX
            )
        )

        opening_stock_dict = {
            o['item_id']: o for o in opening_stock_data
        }

        # 🔴 FIX 5: Stock Aggregation
        if selected_store_id == 1:

            stock_data = in_stock.objects.filter(
                store_id__is_not_countable=False,
                item_id__in=item_ids
            ).values('item_id').annotate(
                total_stockQty=Coalesce(
                    Sum('stock_qty', output_field=FloatField()),
                    0.0
                )
            )

        else:

            stock_data = in_stock.objects.filter(
                store_id=store_instance,
                item_id__in=item_ids
            ).values('item_id').annotate(
                total_stockQty=Coalesce(
                    Sum('stock_qty', output_field=FloatField()),
                    0.0
                )
            )

        stock_dict = {
            s['item_id']: s['total_stockQty']
            for s in stock_data
        }

        # 🔴 FIX 6: Filter Items
        item_queryset = item_queryset.filter(
            item_id__in=set(list(stock_dict.keys()) + list(opening_stock_dict.keys()))
        )

        serialized_data = []

        # 🔴 FIX 7: Totals
        total_opening_qty = 0.0
        total_opening_price = 0.0
        total_opening_asset = 0.0
        total_stock_qty = 0.0
        total_purchase_price = 0.0
        grand_total_asset_price = 0.0   # 🔴 FIX (new variable)

        for item in item_queryset:

            supplier_name = None
            supplier_dtl = item.item_supplierdtl_set.first()

            if supplier_dtl and supplier_dtl.supplier_id:
                supplier_name = supplier_dtl.supplier_id.supplier_name

            # Opening Stock
            opening_data = opening_stock_dict.get(item.item_id, {})

            opening_stockQty = opening_data.get('opening_stockQty', 0.0)
            opening_stock_price = opening_data.get('opening_stock_price', 0.0)
            Total_op_asset = opening_data.get('Total_op_asset', 0.0)

            # Current Stock
            total_stockQty = stock_dict.get(item.item_id, 0.0)

            try:
                purchase_price = float(item.purchase_price) if item.purchase_price not in (None, '', 'NULL') else 0.0
            except (ValueError, TypeError):
                purchase_price = 0.0

            item_total_asset = total_stockQty * purchase_price  # 🔴 FIX

            # Totals
            total_opening_qty += opening_stockQty
            total_opening_price += opening_stock_price
            total_opening_asset += Total_op_asset
            total_stock_qty += total_stockQty
            total_purchase_price += purchase_price
            grand_total_asset_price += item_total_asset  # 🔴 FIX

            serialized_data.append({
                'item_no': item.item_no,
                'item_name': item.item_name,
                'item_type_name': item.type_id.type_name if item.type_id else "Unknown",
                'item_uom': item.item_uom_id.item_uom_name if item.item_uom_id else "Unknown",
                'item_supplier': supplier_name,

                'opening_stockQty': opening_stockQty,
                'opening_stock_price': opening_stock_price,
                'Total_op_asset': Total_op_asset,

                'total_stockQty': total_stockQty,
                'item_p_price': purchase_price,
                'total_asset_price': item_total_asset,
            })

        # 🔴 FIX 8: Total Row
        total_row = {
            'opening_stockQty': total_opening_qty,
            'opening_stock_price': total_opening_price,
            'Total_op_asset': total_opening_asset,
            'total_stockQty': total_stock_qty,
            'item_p_price': total_purchase_price,
            'total_asset_price': grand_total_asset_price
        }

        context = {
            'data': serialized_data,
            'total_row': total_row,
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

        return render(request, 'fixed_asset/fixed_asset_report.html', context)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
    
    
@login_required
def profitLossReportDtlsViewManagerAPI(request):
    """
    Renders the Profit & Loss HTML report.
    Called via GET with ?org_id=&branch_id=&from_date=&to_date=
    """
    # One Profit & Loss only: the report in Accounts > Reports (built from the double-entry books) replaces this one.
    # To get the old report back for one call, open this URL with &old=1.
    if request.GET.get('old') != '1':
        from urllib.parse import urlencode
        q = {'org': request.GET.get('org_id') or '', 'branch': request.GET.get('branch_id') or '',
             'from': request.GET.get('from_date') or '', 'to': request.GET.get('to_date') or '', 'run': 1}
        return redirect(reverse('fa_report', args=['profit-loss']) + '?' + urlencode({k: v for k, v in q.items() if v != ''}))
    try:
        org_id    = request.GET.get('org_id')
        branch_id = request.GET.get('branch_id')
        from_date = request.GET.get('from_date')
        to_date   = request.GET.get('to_date')
 
        # ── Validation ────────────────────────────────────────
        errors = {}
        if not org_id:
            errors['org_id']    = 'Organisation not selected'
        if not from_date:
            errors['from_date'] = 'From date missing'
        if not to_date:
            errors['to_date']   = 'To date missing'
        if errors:
            return JsonResponse({'errors': errors}, status=400)
 
        from_date_obj = datetime.strptime(from_date, '%Y-%m-%d').date()
        to_date_obj   = datetime.strptime(to_date,   '%Y-%m-%d').date()
 
        organization = organizationlst.objects.filter(org_id=org_id).first()
        branch       = branchslist.objects.filter(branch_id=branch_id).first() if branch_id else None
 
        # ── Base invoice filter ────────────────────────────────
        inv_filter = dict(
            org_id=org_id,
            invoice_date__range=(from_date_obj, to_date_obj),
            is_cancel=False,
        )
        if branch_id:
            inv_filter['branch_id'] = branch_id
 
        # ══════════════════════════════════════════════════════
        #  1. SALES / REVENUE
        # ══════════════════════════════════════════════════════
        invoices    = invoice_list.objects.filter(**inv_filter)
        inv_ids     = invoices.values_list('inv_id', flat=True)
        inv_details = invoicedtl_list.objects.filter(inv_id__in=inv_ids)
 
        gross_sales = sum(
            d.sales_rate * d.qty for d in inv_details
        )
 
        sales_return = sum(
            d.sales_rate * d.is_cancel_qty for d in inv_details
        )
 
        trade_discount = sum(
            ((d.item_w_dis / d.qty) * (d.qty - d.is_cancel_qty))
            + ((d.gross_dis  / d.qty) * (d.qty - d.is_cancel_qty))
            for d in inv_details
            if d.qty and d.qty > 0
        )
 
        vat_collected = sum(
            (d.gross_vat_tax / d.qty) * (d.qty - d.is_cancel_qty)
            for d in inv_details
            if d.qty and d.qty > 0
        )
 
        net_sales = round(gross_sales - sales_return - trade_discount, 2)
 
        # ══════════════════════════════════════════════════════
        #  2. COST OF GOODS SOLD (COGS)
        #     NOTE: rent_others_exps is NOT used here at all.
        # ══════════════════════════════════════════════════════
 
        # ── Opening Stock ──────────────────────────────────────
        opening_stock_qs = opening_stockdtl.objects.filter(
            op_st_id__id_org=org_id,
            opening_date__lt=from_date_obj,
            is_approved=True,
        )
        if branch_id:
            opening_stock_qs = opening_stock_qs.filter(op_st_id__branch_id=branch_id)
        opening_stock_amt = sum(
            (s.op_item_qty or 0) * (s.unit_price or 0) for s in opening_stock_qs
        )
 
        # ──────────────────────────────────────────────────────
        #  TOTAL PURCHASE
        #  Sources:
        #    a) without_GRNdtl          → wo_grn_qty  * unit_price
        #    b) local_purchasedtl       → lp_rec_qty  * unit_price
        #    c) po_receive_details      → receive_qty  * purchase_orderdtls.unit_price
        #    d) po_return_received_details → ret_rec_qty * purchase_orderdtls.unit_price
        #    e) manual_return_receivedtl → manu_ret_rec_qty * unit_price
        # ──────────────────────────────────────────────────────
 
        # a) without_GRNdtl
        wo_grn_lines = without_GRNdtl.objects.filter(
            wo_grn_id__id_org=org_id,
            wo_grn_id__is_approved=True,
            wo_grn_date__range=(from_date_obj, to_date_obj),
        )
        if branch_id:
            wo_grn_lines = wo_grn_lines.filter(wo_grn_id__branch_id=branch_id)
 
        # b) local_purchasedtl
        lp_lines = local_purchasedtl.objects.filter(
            lp_id__id_org=org_id,
            lp_id__is_approved=True,
            lp_rec_date__range=(from_date_obj, to_date_obj),
        )
        if branch_id:
            lp_lines = lp_lines.filter(lp_id__branch_id=branch_id)
 
        # c) po_receive_details
        po_rec_lines = po_receive_details.objects.filter(
            po_id__id_org=org_id,
            po_id__is_approved=True,
            po_id__is_received=True,
            po_id__transaction_date__range=(from_date_obj, to_date_obj),
            is_received=True,
        ).select_related('po_id', 'item_id')
        if branch_id:
            po_rec_lines = po_rec_lines.filter(po_id__branch_id=branch_id)
 
        # d) po_return_received_details
        po_ret_rec_lines = po_return_received_details.objects.filter(
            po_id__id_org=org_id,
            po_id__is_approved=True,
            po_id__transaction_date__range=(from_date_obj, to_date_obj),
            is_return_received=True,
        ).select_related('po_id', 'item_id')
        if branch_id:
            po_ret_rec_lines = po_ret_rec_lines.filter(po_id__branch_id=branch_id)
 
        # e) manual_return_receivedtl
        manual_ret_lines = manual_return_receivedtl.objects.filter(
            manu_ret_rec_id__id_org=org_id,
            manu_ret_rec_id__is_approved=True,
            manu_ret_rec_date__range=(from_date_obj, to_date_obj),
        )
        if branch_id:
            manual_ret_lines = manual_ret_lines.filter(manu_ret_rec_id__branch_id=branch_id)
 
        # Build purchase_orderdtls unit_price lookup for c) and d)
        # key: (po_id pk, item_id pk) → unit_price
        all_po_ids_for_purchase = set(
            list(po_rec_lines.values_list('po_id_id', flat=True))
            + list(po_ret_rec_lines.values_list('po_id_id', flat=True))
        )
        podtl_price_map = {}          # (po_id, item_id) → unit_price
        if all_po_ids_for_purchase:
            for podtl in purchase_orderdtls.objects.filter(
                po_id__in=all_po_ids_for_purchase
            ):
                podtl_price_map[(podtl.po_id_id, podtl.item_id_id)] = (
                    podtl.unit_price or 0
                )
 
        # ── Calculate Total Purchase ───────────────────────────
        total_purchase = (
            # a) without_GRNdtl
            sum((l.wo_grn_qty or 0) * (l.unit_price or 0) for l in wo_grn_lines)
            # b) local_purchasedtl
            + sum((l.lp_rec_qty or 0) * (l.unit_price or 0) for l in lp_lines)
            # c) po_receive_details — unit_price from purchase_orderdtls
            + sum(
                (l.receive_qty or 0) * podtl_price_map.get((l.po_id_id, l.item_id_id), 0)
                for l in po_rec_lines
            )
            # d) po_return_received_details — unit_price from purchase_orderdtls
            + sum(
                (l.ret_rec_qty or 0) * podtl_price_map.get((l.po_id_id, l.item_id_id), 0)
                for l in po_ret_rec_lines
            )
            # e) manual_return_receivedtl
            + sum((l.manu_ret_rec_qty or 0) * (l.unit_price or 0) for l in manual_ret_lines)
        )
 
        # ──────────────────────────────────────────────────────
        #  PURCHASE RETURN
        #  Sources:
        #    a) grn_return_details  → (return_qty - is_cancel_qty) * unit_price
        #    b) lp_return_details   → (lp_return_qty - is_cancel_qty)
        #                             * local_purchasedtl.unit_price
        #    c) po_return_details   → return_qty * purchase_orderdtls.unit_price
        #  NOTE: dis_percentage from the parent/detail table is applied
        #        to each line → net return amount = amount * (1 - dis%/100)
        # ──────────────────────────────────────────────────────
 
        # a) grn_return_details
        #    dis_percentage lives on grn_return_details itself
        grn_ret_lines = grn_return_details.objects.filter(
            id_org=org_id,
            is_canceled=False,
            is_returned=True,
            wo_grn_id__transaction_date__range=(from_date_obj, to_date_obj),
        )
        if branch_id:
            grn_ret_lines = grn_ret_lines.filter(branch_id=branch_id)
 
        # b) lp_return_details
        #    unit_price & dis_percentage come from local_purchasedtl
        lp_ret_lines = lp_return_details.objects.filter(
            lp_id__id_org=org_id,
            is_canceled=False,
            is_returned=True,
            lp_id__transaction_date__range=(from_date_obj, to_date_obj),
        ).select_related('lp_id', 'item_id')
        if branch_id:
            lp_ret_lines = lp_ret_lines.filter(lp_id__branch_id=branch_id)
 
        # Build lp detail map: (lp_id pk, item_id pk) → (unit_price, dis_percentage)
        lp_ids_for_ret = list(
            lp_ret_lines.values_list('lp_id_id', flat=True).distinct()
        )
        lpdtl_map = {}          # (lp_id, item_id) → (unit_price, dis_percentage)
        if lp_ids_for_ret:
            for lpdtl in local_purchasedtl.objects.filter(lp_id__in=lp_ids_for_ret):
                lpdtl_map[(lpdtl.lp_id_id, lpdtl.item_id_id)] = (
                    lpdtl.unit_price or 0,
                    lpdtl.dis_percentage or 0,
                )
 
        # c) po_return_details
        #    unit_price from purchase_orderdtls
        #    dis_percentance from purchase_order_list (parent header)
        po_ret_lines = po_return_details.objects.filter(
            po_id__id_org=org_id,
            is_returned=True,
            po_id__transaction_date__range=(from_date_obj, to_date_obj),
        ).select_related('po_id', 'item_id')
        if branch_id:
            po_ret_lines = po_ret_lines.filter(po_id__branch_id=branch_id)
 
        po_ids_for_ret = list(
            po_ret_lines.values_list('po_id_id', flat=True).distinct()
        )
        podtl_ret_price_map = {}   # (po_id, item_id) → unit_price
        po_dis_map          = {}   # po_id → dis_percentance (from purchase_order_list)
        if po_ids_for_ret:
            for podtl in purchase_orderdtls.objects.filter(po_id__in=po_ids_for_ret):
                podtl_ret_price_map[(podtl.po_id_id, podtl.item_id_id)] = (
                    podtl.unit_price or 0
                )
            for po in purchase_order_list.objects.filter(po_id__in=po_ids_for_ret):
                po_dis_map[po.po_id] = po.dis_percentance or 0
 
        # ── Calculate Purchase Return ──────────────────────────
        purchase_return = 0.0
 
        # a) grn_return_details
        for r in grn_ret_lines:
            qty    = (r.return_qty or 0) - (r.is_cancel_qty or 0)
            amount = qty * (r.unit_price or 0)
            dis    = (r.dis_percentage or 0) / 100.0
            purchase_return += amount * (1.0 - dis)
 
        # b) lp_return_details (unit_price & dis% from local_purchasedtl)
        for r in lp_ret_lines:
            up, dis_pct = lpdtl_map.get((r.lp_id_id, r.item_id_id), (0, 0))
            qty    = (r.lp_return_qty or 0) - (r.is_cancel_qty or 0)
            amount = qty * up
            dis    = dis_pct / 100.0
            purchase_return += amount * (1.0 - dis)
 
        # c) po_return_details (unit_price from purchase_orderdtls,
        #    dis% from purchase_order_list)
        for r in po_ret_lines:
            up      = podtl_ret_price_map.get((r.po_id_id, r.item_id_id), 0)
            dis_pct = po_dis_map.get(r.po_id_id, 0)
            qty     = r.return_qty or 0
            amount  = qty * up
            dis     = dis_pct / 100.0
            purchase_return += amount * (1.0 - dis)
 
        purchase_return = round(purchase_return, 2)
 
        # ──────────────────────────────────────────────────────
        #  PURCHASE DISCOUNT
        #  Sources:
        #    a) without_GRNdtl.dis_percentage
        #    b) local_purchasedtl.dis_percentage
        #    c) manual_return_receivedtl.dis_percentage
        #  Discount amount per line = (qty * unit_price) * (dis_percentage / 100)
        # ──────────────────────────────────────────────────────
        purchase_discount = 0.0
 
        # a) without_GRNdtl
        for l in wo_grn_lines:
            amt = (l.wo_grn_qty or 0) * (l.unit_price or 0)
            purchase_discount += amt * ((l.dis_percentage or 0) / 100.0)
 
        # b) local_purchasedtl
        for l in lp_lines:
            amt = (l.lp_rec_qty or 0) * (l.unit_price or 0)
            purchase_discount += amt * ((l.dis_percentage or 0) / 100.0)
 
        # c) manual_return_receivedtl
        for l in manual_ret_lines:
            amt = (l.manu_ret_rec_qty or 0) * (l.unit_price or 0)
            purchase_discount += amt * ((l.dis_percentage or 0) / 100.0)
 
        purchase_discount = round(purchase_discount, 2)
 
        # ──────────────────────────────────────────────────────
        #  FREIGHT / CARRYING LIFTING COST
        #  Source: without_GRN.carrying_lifting_cost (approved GRNs in period)
        #  NOTE: rent_others_exps is NOT used for COGS.
        # ──────────────────────────────────────────────────────
        freight_qs = without_GRN.objects.filter(
            id_org=org_id,
            is_approved=True,
            transaction_date__range=(from_date_obj, to_date_obj),
        )
        if branch_id:
            freight_qs = freight_qs.filter(branch_id=branch_id)
        freight_amt = round(
            sum(float(g.carrying_lifting_cost or 0) for g in freight_qs), 2
        )
 
        # ── Net Purchase & COGS ────────────────────────────────
        net_purchase    = round(total_purchase - purchase_return - purchase_discount + freight_amt, 2)
        goods_available = round(opening_stock_amt + net_purchase, 2)
 
        closing_stock_qs = opening_stockdtl.objects.filter(
            op_st_id__id_org=org_id,
            opening_date__lte=to_date_obj,
            is_approved=True,
        )
        if branch_id:
            closing_stock_qs = closing_stock_qs.filter(op_st_id__branch_id=branch_id)
        closing_stock_amt = sum(
            (s.op_item_qty or 0) * (s.unit_price or 0) for s in closing_stock_qs
        )
 
        total_cogs       = round(goods_available - closing_stock_amt, 2)
        gross_profit     = round(net_sales - total_cogs, 2)
        gross_margin_pct = round((gross_profit / net_sales * 100), 1) if net_sales else 0
 
        # ══════════════════════════════════════════════════════
        #  3. OPERATING EXPENSES
        # ══════════════════════════════════════════════════════
 
        # ── Selling & Distribution (buyer carrying cost linked to invoices) ──
        transport_exps = rent_others_exps.objects.filter(
            org_id=org_id,
            is_buyer=True,
            is_carrying_cost=True,
            is_canceled=False,
            inv_id__in=inv_ids,
        )
        delivery_transport = sum(r.other_exps_amt for r in transport_exps)
 
        sales_commission  = 0
        advertising_promo = 0
        packaging_cost    = 0
 
        subtotal_selling = round(
            sales_commission + advertising_promo + delivery_transport + packaging_cost, 2
        )
 
        # ── Employee Salary ────────────────────────────────────
        salary_year_month_pairs = []
        _yr, _mo = from_date_obj.year, from_date_obj.month
        _end_yr, _end_mo = to_date_obj.year, to_date_obj.month
        while (_yr, _mo) <= (_end_yr, _end_mo):
            salary_year_month_pairs.append((_yr, _mo))
            _mo += 1
            if _mo > 12:
                _mo = 1
                _yr += 1
 
        salary_ym_q = Q()
        for _yr, _mo in salary_year_month_pairs:
            salary_ym_q |= Q(salary_year=_yr, salary_month=_mo)
 
        salary_base_filter = dict(org_id=org_id, is_active=True)
        if branch_id:
            salary_base_filter['branch_id'] = branch_id
 
        salary_qs = employeesalary.objects.filter(salary_ym_q, **salary_base_filter)
        employee_salary = float(salary_qs.aggregate(v=Sum('net_salary'))['v'] or 0)
        employee_bonus = float(salary_qs.aggregate(v=Sum('bonus'))['v'] or 0)
 
        # ── Dynamic General Expenses ───────────────────────────
        # is_seller=False, is_buyer=False, is_carrying_cost=False
        general_exps_qs = rent_others_exps.objects.filter(
            org_id=org_id,
            is_seller=False,
            is_buyer=False,
            is_carrying_cost=False,
            is_canceled=False,
            other_exps_date__range=(from_date_obj, to_date_obj),
        ).select_related('lookup_id')
        if branch_id:
            general_exps_qs = general_exps_qs.filter(branch_id=branch_id)
 
        _raw_heads = OrderedDict()
        for exp in general_exps_qs:
            head_name = (
                exp.lookup_id.name
                if exp.lookup_id and exp.lookup_id.name
                else 'Others'
            )
            _raw_heads[head_name] = _raw_heads.get(head_name, 0.0) + float(exp.other_exps_amt or 0)
 
        dynamic_expense_list = [
            {'name': name, 'amt': "{:,.2f}".format(round(amt, 2))}
            for name, amt in _raw_heads.items()
        ]
        total_general_exps = sum(_raw_heads.values())
 
        # ── Seller Carrying / Lifting Cost (is_seller=True) ────
        seller_carrying_qs = rent_others_exps.objects.filter(
            org_id=org_id,
            is_seller=True,
            is_canceled=False,
            other_exps_date__range=(from_date_obj, to_date_obj),
        )
        if branch_id:
            seller_carrying_qs = seller_carrying_qs.filter(branch_id=branch_id)
        seller_carrying_amt = sum(float(r.other_exps_amt or 0) for r in seller_carrying_qs)
 
        # ── Admin Sub-total & Total OpEx ──────────────────────
        subtotal_admin   = round(employee_salary + employee_bonus + total_general_exps + seller_carrying_amt, 2)
        total_opex       = round(subtotal_selling + subtotal_admin, 2)
        operating_income = round(gross_profit - total_opex, 2)   # EBIT
 
        # ══════════════════════════════════════════════════════
        #  4. OTHER INCOME / NON-OPERATING
        # ══════════════════════════════════════════════════════
        interest_income  = 0
        rental_income    = 0
        bank_charges     = 0
        other_income_amt = 0
 
        net_other_income      = round(interest_income + rental_income - bank_charges + other_income_amt, 2)
        net_profit_before_tax = round(operating_income + net_other_income, 2)
 
        # ══════════════════════════════════════════════════════
        #  5. TAX
        # ══════════════════════════════════════════════════════
        income_tax_rate      = Decimal('0')
        tax_provision        = round(float(net_profit_before_tax) * float(income_tax_rate) / 100, 2)
        net_profit_after_tax = round(net_profit_before_tax - tax_provision, 2)
 
        net_margin_pct = round((net_profit_after_tax / net_sales * 100), 1) if net_sales else 0
 
        # ── Payment / Collection summary ──────────────────────
        payments_qs = payment_list.objects.filter(
            inv_id__in=inv_ids,
            pay_date__range=(from_date_obj, to_date_obj),
        )
        total_collection = float(payments_qs.aggregate(v=Sum('pay_amt'))['v'] or 0)
        total_due        = round(net_sales - total_collection, 2)
 
        # ══════════════════════════════════════════════════════
        #  BUILD CONTEXT
        # ══════════════════════════════════════════════════════
        def fmt(v):
            return "{:,.2f}".format(round(float(v), 2))
 
        def fmt_pct(v):
            return "{:.1f}%".format(float(v))
 
        context = {
            # Org / Branch
            'org_name':    organization.org_name if organization else '',
            'org_address': organization.address  if organization else '',
            'org_email':   organization.email    if organization else '',
            'org_website': organization.website  if organization else '',
            'org_hotline': organization.hotline  if organization else '',
            'branch_name': branch.branch_name    if branch else 'All Branches',
            'from_date':   from_date_obj,
            'to_date':     to_date_obj,
 
            # 1. Sales
            'gross_sales':       fmt(gross_sales),
            'sales_return':      fmt(sales_return),
            'trade_discount':    fmt(trade_discount),
            'net_sales':         fmt(net_sales),
 
            # 2. COGS
            'opening_stock_amt': fmt(opening_stock_amt),
            'total_purchase':    fmt(total_purchase),
            'purchase_return':   fmt(purchase_return),
            'purchase_discount': fmt(purchase_discount),
            'freight_amt':       fmt(freight_amt),
            'net_purchase':      fmt(net_purchase),
            'goods_available':   fmt(goods_available),
            'closing_stock_amt': fmt(closing_stock_amt),
            'total_cogs':        fmt(total_cogs),
            'gross_profit':      fmt(gross_profit),
            'gross_margin_pct':  fmt_pct(gross_margin_pct),
 
            # 3. Operating Expenses — Selling
            'sales_commission':   fmt(sales_commission),
            'advertising_promo':  fmt(advertising_promo),
            'delivery_transport': fmt(delivery_transport),
            'packaging_cost':     fmt(packaging_cost),
            'subtotal_selling':   fmt(subtotal_selling),
 
            # 3. Operating Expenses — Admin
            'employee_salary':      fmt(employee_salary),
            'employee_bonus':      fmt(employee_bonus),
            'dynamic_expense_list': dynamic_expense_list,
            'seller_carrying_amt':  fmt(seller_carrying_amt),
            'subtotal_admin':       fmt(subtotal_admin),
            'total_opex':           fmt(total_opex),
            'operating_income':     fmt(operating_income),
 
            # 4. Other Income
            'interest_income':       fmt(interest_income),
            'rental_income':         fmt(rental_income),
            'bank_charges':          fmt(bank_charges),
            'other_income_amt':      fmt(other_income_amt),
            'net_other_income':      fmt(net_other_income),
            'net_profit_before_tax': fmt(net_profit_before_tax),
 
            # 5. Tax
            'income_tax_rate':      str(income_tax_rate),
            'tax_provision':        fmt(tax_provision),
            'net_profit_after_tax': fmt(net_profit_after_tax),
            'net_margin_pct':       fmt_pct(net_margin_pct),
 
            # Payment
            'total_collection': fmt(total_collection),
            'total_due':        fmt(total_due),
            'vat_collected':    fmt(vat_collected),
        }
 
        return render(request, 'fixed_asset/profit_loss_report.html', context)
 
    except Exception as e:
        import traceback
        return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=500)






# def profitLossReportDtlsViewManagerAPI(request):
#     """
#     Renders the Profit & Loss HTML report.
#     Called via GET with ?org_id=&branch_id=&from_date=&to_date=
#     """
#     try:
#         org_id    = request.GET.get('org_id')
#         branch_id = request.GET.get('branch_id')
#         from_date = request.GET.get('from_date')
#         to_date   = request.GET.get('to_date')
 
#         # ── Validation ────────────────────────────────────────
#         errors = {}
#         if not org_id:
#             errors['org_id'] = 'Organisation not selected'
#         if not from_date:
#             errors['from_date'] = 'From date missing'
#         if not to_date:
#             errors['to_date'] = 'To date missing'
#         if errors:
#             return JsonResponse({'errors': errors}, status=400)
 
#         from_date_obj = datetime.strptime(from_date, '%Y-%m-%d').date()
#         to_date_obj   = datetime.strptime(to_date,   '%Y-%m-%d').date()
 
#         organization = organizationlst.objects.filter(org_id=org_id).first()
#         branch       = branchslist.objects.filter(branch_id=branch_id).first() if branch_id else None
 
#         # ── Base filter kwargs (branch optional) ───────────────
#         inv_filter = dict(
#             org_id=org_id,
#             invoice_date__range=(from_date_obj, to_date_obj),
#             is_cancel=False,
#         )
#         if branch_id:
#             inv_filter['branch_id'] = branch_id
 
#         # ══════════════════════════════════════════════════════
#         #  1. SALES / REVENUE
#         # ══════════════════════════════════════════════════════
#         invoices = invoice_list.objects.filter(**inv_filter)
#         inv_ids  = invoices.values_list('inv_id', flat=True)
 
#         # All invoice details for these invoices
#         inv_details = invoicedtl_list.objects.filter(inv_id__in=inv_ids)
 
#         # Gross Sales  = sum(sales_rate × qty)  for all lines
#         gross_sales = inv_details.aggregate(
#             v=Sum('sales_rate') * 1  # placeholder — calculated below
#         )
#         # Manual calculation (rate × qty)
#         gross_sales = sum(
#             d.sales_rate * d.qty for d in inv_details
#         )
 
#         # Sales Return = sum(sales_rate × cancel_qty)
#         sales_return = sum(
#             d.sales_rate * d.is_cancel_qty for d in inv_details
#         )
 
#         # Trade Discount = item_w_dis + gross_dis (on non-cancelled qty)
#         trade_discount = sum(
#             ((d.item_w_dis / d.qty) * (d.qty - d.is_cancel_qty))
#             + ((d.gross_dis  / d.qty) * (d.qty - d.is_cancel_qty))
#             for d in inv_details
#             if d.qty and d.qty > 0
#         )
 
#         # VAT / Tax collected
#         vat_collected = sum(
#             (d.gross_vat_tax / d.qty) * (d.qty - d.is_cancel_qty)
#             for d in inv_details
#             if d.qty and d.qty > 0
#         )
 
#         net_sales = round(gross_sales - sales_return - trade_discount, 2)
 
#         # ══════════════════════════════════════════════════════
#         #  2. COST OF GOODS SOLD (COGS)
#         # ══════════════════════════════════════════════════════
#         purchase_filter = dict(org_id=org_id, is_approved=True)
#         if branch_id:
#             purchase_filter['branch_id'] = branch_id
 
#         # Opening Stock  — approved opening stock lines before from_date
#         opening_stock_val = opening_stockdtl.objects.filter(
#             op_st_id__id_org=org_id,
#             opening_date__lt=from_date_obj,
#             is_approved=True,
#         )
#         if branch_id:
#             opening_stock_val = opening_stock_val.filter(op_st_id__branch_id=branch_id)
#         opening_stock_amt = sum(
#             (s.op_item_qty or 0) * (s.unit_price or 0) for s in opening_stock_val
#         )
 
#         # Total Purchase (without-GRN + local purchase) in date range
#         wo_grn_lines = without_GRNdtl.objects.filter(
#             wo_grn_id__id_org=org_id,
#             wo_grn_id__is_approved=True,
#             wo_grn_date__range=(from_date_obj, to_date_obj),
#         )
#         if branch_id:
#             wo_grn_lines = wo_grn_lines.filter(wo_grn_id__branch_id=branch_id)
 
#         lp_lines = local_purchasedtl.objects.filter(
#             lp_id__id_org=org_id,
#             lp_id__is_approved=True,
#             lp_rec_date__range=(from_date_obj, to_date_obj),
#         )
#         if branch_id:
#             lp_lines = lp_lines.filter(lp_id__branch_id=branch_id)
 
#         total_purchase = sum(
#             (l.wo_grn_qty or 0) * (l.unit_price or 0) for l in wo_grn_lines
#         ) + sum(
#             (l.lp_rec_qty or 0) * (l.unit_price or 0) for l in lp_lines
#         )
 
#         # Purchase Return — carrying cost from seller side
#         purchase_return_cost = rent_others_exps.objects.filter(
#             org_id=org_id,
#             is_buyer=False,
#             is_canceled=False,
#             other_exps_date__range=(from_date_obj, to_date_obj),
#         )
#         if branch_id:
#             purchase_return_cost = purchase_return_cost.filter(branch_id=branch_id)
#         purchase_return = sum(r.other_exps_amt for r in purchase_return_cost)
 
#         # Purchase Discount — from GRN dis_percentage
#         purchase_discount = sum(
#             ((l.wo_grn_qty or 0) * (l.unit_price or 0)) * ((l.dis_percentage or 0) / 100)
#             for l in wo_grn_lines
#         ) + sum(
#             ((l.lp_rec_qty or 0) * (l.unit_price or 0)) * ((l.dis_percentage or 0) / 100)
#             for l in lp_lines
#         )
 
#         # Freight / carrying cost (buyer side)
#         freight_cost = rent_others_exps.objects.filter(
#             org_id=org_id,
#             is_buyer=True,
#             is_canceled=False,
#             other_exps_date__range=(from_date_obj, to_date_obj),
#         )
#         if branch_id:
#             freight_cost = freight_cost.filter(branch_id=branch_id)
#         freight_amt = sum(r.other_exps_amt for r in freight_cost)
 
#         net_purchase = round(total_purchase - purchase_return - purchase_discount + freight_amt, 2)
#         goods_available = round(opening_stock_amt + net_purchase, 2)
 
#         # Closing Stock — approved opening stock at end of period (approximate)
#         closing_stock_val = opening_stockdtl.objects.filter(
#             op_st_id__id_org=org_id,
#             opening_date__lte=to_date_obj,
#             is_approved=True,
#         )
#         if branch_id:
#             closing_stock_val = closing_stock_val.filter(op_st_id__branch_id=branch_id)
#         closing_stock_amt = sum(
#             (s.op_item_qty or 0) * (s.unit_price or 0) for s in closing_stock_val
#         )
 
#         total_cogs     = round(goods_available - closing_stock_amt, 2)
#         gross_profit   = round(net_sales - total_cogs, 2)
#         gross_margin_pct = round((gross_profit / net_sales * 100), 1) if net_sales else 0
 
#         # ══════════════════════════════════════════════════════
#         #  3. OPERATING EXPENSES
#         # ══════════════════════════════════════════════════════
#         # — Selling & Distribution —
#         # Transport / Delivery from rent_others_exps (is_carrying_cost=True, buyer)
#         transport_exps = rent_others_exps.objects.filter(
#             org_id=org_id,
#             is_buyer=True,
#             is_carrying_cost=True,
#             is_canceled=False,
#             inv_id__in=inv_ids,
#         )
#         delivery_transport = sum(r.other_exps_amt for r in transport_exps)
 
#         # Other selling expenses (not carrying cost)
#         other_selling_exps = rent_others_exps.objects.filter(
#             org_id=org_id,
#             is_buyer=True,
#             is_carrying_cost=False,
#             is_canceled=False,
#             inv_id__in=inv_ids,
#         )
#         sales_commission  = 0   # extend if you have a commission model
#         advertising_promo = 0   # extend if you track this separately
#         packaging_cost    = 0   # extend if tracked
 
#         subtotal_selling = round(
#             sales_commission + advertising_promo + delivery_transport + packaging_cost, 2
#         )
 
#         # — General & Administrative —
#         salary_filter = dict(org_id=org_id, is_active=True)
#         if branch_id:
#             salary_filter['branch_id'] = branch_id
 
#         salary_qs = employeesalary.objects.filter(
#             **salary_filter,
#             payment_date__range=(from_date_obj, to_date_obj),
#         )
#         employee_salary = float(
#             salary_qs.aggregate(v=Sum('net_salary'))['v'] or 0
#         )
 
#         # Other admin expenses from lookup (electricity, water, rent, etc.)
#         admin_exps_qs = rent_others_exps.objects.filter(
#             org_id=org_id,
#             is_seller=True,
#             is_canceled=False,
#             other_exps_date__range=(from_date_obj, to_date_obj),
#         )
#         if branch_id:
#             admin_exps_qs = admin_exps_qs.filter(branch_id=branch_id)
 
#         # Group by lookup reason name
#         rent_amt         = 0
#         electricity_amt  = 0
#         water_gas_amt    = 0
#         internet_amt     = 0
#         insurance_amt    = 0
#         depreciation_amt = 0
#         repairs_amt      = 0
#         misc_amt         = 0
 
#         for exp in admin_exps_qs:
#             reason = (exp.other_exps_reason or '').lower()
#             amt    = exp.other_exps_amt or 0
#             if 'rent' in reason:
#                 rent_amt += amt
#             elif 'electric' in reason:
#                 electricity_amt += amt
#             elif 'water' in reason or 'gas' in reason:
#                 water_gas_amt += amt
#             elif 'internet' in reason or 'phone' in reason:
#                 internet_amt += amt
#             elif 'insurance' in reason:
#                 insurance_amt += amt
#             elif 'depreciation' in reason:
#                 depreciation_amt += amt
#             elif 'repair' in reason or 'maintenance' in reason:
#                 repairs_amt += amt
#             else:
#                 misc_amt += amt
 
#         subtotal_admin = round(
#             employee_salary + rent_amt + electricity_amt + water_gas_amt
#             + internet_amt + 0 + insurance_amt  # office supplies = 0
#             + depreciation_amt + repairs_amt + misc_amt, 2
#         )
#         total_opex     = round(subtotal_selling + subtotal_admin, 2)
#         operating_income = round(gross_profit - total_opex, 2)   # EBIT
 
#         # ══════════════════════════════════════════════════════
#         #  4. OTHER INCOME / NON-OPERATING
#         # ══════════════════════════════════════════════════════
#         interest_income  = 0   # extend: bank/FDR model
#         rental_income    = 0   # extend: subletting model
#         bank_charges     = 0   # extend: bank loan interest
#         other_income_amt = 0   # extend: miscellaneous
 
#         net_other_income   = round(
#             interest_income + rental_income - bank_charges + other_income_amt, 2
#         )
#         net_profit_before_tax = round(operating_income + net_other_income, 2)  # EBT
 
#         # ══════════════════════════════════════════════════════
#         #  5. TAX
#         # ══════════════════════════════════════════════════════
#         income_tax_rate = Decimal('0')   # set your tax % here e.g. Decimal('10')
#         tax_provision   = round(float(net_profit_before_tax * float(income_tax_rate) / 100), 2)
#         net_profit_after_tax = round(net_profit_before_tax - tax_provision, 2)
 
#         # ══════════════════════════════════════════════════════
#         #  SUMMARY METRICS
#         # ══════════════════════════════════════════════════════
#         net_margin_pct = round((net_profit_after_tax / net_sales * 100), 1) if net_sales else 0
 
#         # ── Payment / Collection summary ──────────────────────
#         payments_qs = payment_list.objects.filter(
#             inv_id__in=inv_ids,
#             pay_date__range=(from_date_obj, to_date_obj),
#         )
#         total_collection = float(payments_qs.aggregate(v=Sum('pay_amt'))['v'] or 0)
#         total_due        = round(net_sales - total_collection, 2)   # simplified
 
#         # ══════════════════════════════════════════════════════
#         #  BUILD CONTEXT
#         # ══════════════════════════════════════════════════════
#         def fmt(v):
#             """Format float to 2 decimal places with comma."""
#             return "{:,.2f}".format(round(float(v), 2))
 
#         def fmt_pct(v):
#             return "{:.1f}%".format(float(v))
 
#         context = {
#             # Org / Branch
#             'org_name':    organization.org_name    if organization else '',
#             'org_address': organization.address     if organization else '',
#             'org_email':   organization.email       if organization else '',
#             'org_website': organization.website     if organization else '',
#             'org_hotline': organization.hotline     if organization else '',
#             'branch_name': branch.branch_name       if branch else 'All Branches',
#             'from_date':   from_date_obj,
#             'to_date':     to_date_obj,
 
#             # 1. Sales
#             'gross_sales':       fmt(gross_sales),
#             'sales_return':      fmt(sales_return),
#             'trade_discount':    fmt(trade_discount),
#             'net_sales':         fmt(net_sales),
 
#             # 2. COGS
#             'opening_stock_amt': fmt(opening_stock_amt),
#             'total_purchase':    fmt(total_purchase),
#             'purchase_return':   fmt(purchase_return),
#             'purchase_discount': fmt(purchase_discount),
#             'freight_amt':       fmt(freight_amt),
#             'net_purchase':      fmt(net_purchase),
#             'goods_available':   fmt(goods_available),
#             'closing_stock_amt': fmt(closing_stock_amt),
#             'total_cogs':        fmt(total_cogs),
#             'gross_profit':      fmt(gross_profit),
#             'gross_margin_pct':  fmt_pct(gross_margin_pct),
 
#             # 3. Operating Expenses — Selling
#             'sales_commission':   fmt(sales_commission),
#             'advertising_promo':  fmt(advertising_promo),
#             'delivery_transport': fmt(delivery_transport),
#             'packaging_cost':     fmt(packaging_cost),
#             'subtotal_selling':   fmt(subtotal_selling),
#             # Admin
#             'employee_salary':    fmt(employee_salary),
#             'rent_amt':           fmt(rent_amt),
#             'electricity_amt':    fmt(electricity_amt),
#             'water_gas_amt':      fmt(water_gas_amt),
#             'internet_amt':       fmt(internet_amt),
#             'office_supplies':    fmt(0),
#             'insurance_amt':      fmt(insurance_amt),
#             'depreciation_amt':   fmt(depreciation_amt),
#             'repairs_amt':        fmt(repairs_amt),
#             'misc_amt':           fmt(misc_amt),
#             'subtotal_admin':     fmt(subtotal_admin),
#             'total_opex':         fmt(total_opex),
#             'operating_income':   fmt(operating_income),
 
#             # 4. Other Income
#             'interest_income':    fmt(interest_income),
#             'rental_income':      fmt(rental_income),
#             'bank_charges':       fmt(bank_charges),
#             'other_income_amt':   fmt(other_income_amt),
#             'net_other_income':   fmt(net_other_income),
#             'net_profit_before_tax': fmt(net_profit_before_tax),
 
#             # 5. Tax
#             'income_tax_rate':       str(income_tax_rate),
#             'tax_provision':         fmt(tax_provision),
#             'net_profit_after_tax':  fmt(net_profit_after_tax),
#             'net_margin_pct':        fmt_pct(net_margin_pct),
 
#             # Payment
#             'total_collection': fmt(total_collection),
#             'total_due':        fmt(total_due),
#             'vat_collected':    fmt(vat_collected),
#         }
 
#         return render(request, 'fixed_asset/profit_loss_report.html', context)
 
#     except Exception as e:
#         import traceback
#         return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=500)