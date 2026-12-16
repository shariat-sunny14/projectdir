import sys
import json
from collections import defaultdict
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.utils import timezone
from datetime import datetime
from django.utils.timezone import now
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField
from django.db import transaction
from django.contrib import messages
from item_setup.models import items
from store_setup.models import store
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from organizations.models import branchslist, organizationlst
from stock_list.stock_qty import get_available_qty
from user_auth.utils.notification_data_context import save_notification_data_json
from user_setup.models import access_list
from supplier_setup.models import suppliers
from G_R_N_with_without.models import without_GRN, without_GRNdtl
from stock_list.models import in_stock, stock_lists
from stock_list.stock_service import add_movement
from stock_list.submit_guard import block_double_submit
from item_pos.models import invoicedtl_list
from opening_stock.models import opening_stockdtl
from others_setup.models import item_type
from django.contrib.auth import get_user_model

from without_G_R_N_return.models import grn_return_details
User = get_user_model()


@login_required()
def withoutGRNReturnedlistAPI(request):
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
    return render(request, 'G_R_N_without_return/without_grn_return_list.html', context)


@login_required()
def getWGRNReturnListDetailsAPI(request):
    org_id_wise_filter = request.GET.get('filter_org', '')
    branch_id_wise_filter = request.GET.get('filter_branch', '')
    po_start = request.GET.get('op_start')
    po_end = request.GET.get('op_end')

    filter_kwargs = Q()  # Initialize an empty Q object

    # Add org_id filter condition only if org_id_wise_filter is not empty
    if org_id_wise_filter:
        filter_kwargs &= Q(id_org=org_id_wise_filter)

    if branch_id_wise_filter:
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)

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
    wo_grn_data = without_GRN.objects.filter(filter_kwargs, is_approved=True).order_by('-wo_grn_id')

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
        })

    return JsonResponse({'data': data})


@login_required()
def grnReturnDetailsManagerAPI(request):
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
    
    context = {
        'org_list': org_list,
    }
    return render(request, 'G_R_N_without_return/without_grn_return.html', context)


@login_required()
def get_without_grn_details(request):
    wo_grn_id = request.GET.get('wo_grn_id')
    if not wo_grn_id:
        return JsonResponse({'error': 'wo_grn_id is required'}, status=400)

    try:
        # Fetch the main without_GRN object
        wo_grn = get_object_or_404(without_GRN, wo_grn_id=wo_grn_id)

        # ✅ Fetch related details ordered by store, so same-store rows are
        # consecutive — helps frontend grouping stay clean and predictable.
        details = without_GRNdtl.objects.filter(wo_grn_id=wo_grn).order_by('store_id__store_id')

        # Serialize main data (header-level, e.g. main/current store selected on the form)
        wo_grn_data = {
            'wo_grn_id': wo_grn.wo_grn_id,
            'wo_grn_no': wo_grn.wo_grn_no,
            'transaction_date': wo_grn.transaction_date.strftime('%Y-%m-%d') if wo_grn.transaction_date else None,
            'id_org': wo_grn.id_org.org_id if wo_grn.id_org else None,
            'org_name': wo_grn.id_org.org_name if wo_grn.id_org else None,
            'branch_id': wo_grn.branch_id.branch_id if wo_grn.branch_id else None,
            'branch_name': wo_grn.branch_id.branch_name if wo_grn.branch_id else None,
            'store_id': wo_grn.store_id.store_id if wo_grn.store_id else None,
            'store_name': wo_grn.store_id.store_name if wo_grn.store_id else None,
            'supplier_id': wo_grn.supplier_id.supplier_id if wo_grn.supplier_id else None,
            'supplier_name': wo_grn.supplier_id.supplier_name if wo_grn.supplier_id else None,
            'is_cash': wo_grn.is_cash,
            'is_credit': wo_grn.is_credit,
            'invoice_no': wo_grn.invoice_no,
            'invoice_date': wo_grn.invoice_date.strftime('%Y-%m-%d') if wo_grn.invoice_date else None,
            'remarks': wo_grn.remarks,
            # Add other fields as needed
        }

        # Serialize details — row-wise store diye
        details_data = []
        for detail in details:
            item = detail.item_id
            org_instance = wo_grn.id_org

            # ✅ FIX: header-level wo_grn.store_id na, prottek detail line-er
            # nijer store_id use korte hobe — kono line ekta store-e,
            # onno line onno store-e thakte pare.
            row_store_instance = detail.store_id

            uom_name = ''
            if item and item.item_uom_id:
                uom_name = item.item_uom_id.item_uom_name

            # ✅ FIX: available_qty o row-wise store diye calculate hobe,
            # noyto onno store-er stock dekhabe.
            available_qty = get_available_qty(
                item_id=item,
                store_id=row_store_instance,
                org_id=org_instance
            )

            # ----------------------------
            # Fetch total returned_qty from grn_return_details
            # Only count non-canceled, is_returned=True entries
            # ✅ FIX: same item + different store hole return qty mix hoye
            # jete pare, tai store_id o filter-e যোগ kora holo.
            total_returned = grn_return_details.objects.filter(
                wo_grn_id=wo_grn,
                item_id=item,
                store_id=row_store_instance,
            ).aggregate(total=Sum('return_qty'))['total'] or 0

            details_data.append({
                'wo_grndtl_id': detail.wo_grndtl_id,
                'item_id': item.item_id if item else None,
                'item_name': item.item_name if item else '',
                'uom_name': uom_name,
                'stock_qty': available_qty,
                'wo_grn_qty': detail.wo_grn_qty,
                'bonus_qty': detail.bonus_qty,
                'returned_qty': total_returned,
                'unit_price': detail.unit_price,
                'dis_percentage': detail.dis_percentage,
                'item_batch': detail.item_batch,
                'item_no': item.item_no if item else '',
                # ✅ NEW: row-wise store info, mytbody-er moto grouping-er jonno
                'store_id': row_store_instance.store_id if row_store_instance else None,
                'store_name': row_store_instance.store_name if row_store_instance else '',
            })

        return JsonResponse({
            'wo_grn_dataDtls': wo_grn_data,
            'data': details_data
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
    

@login_required()
@csrf_exempt
@transaction.atomic
@block_double_submit()   # double click e 2 ta document (2x stock) hobe na
def sumbit_grn_returned_detailsAPI(request):

    if request.method == 'POST':

        try:
            wo_grn_id = request.POST.get('wo_grn_id')
            main_store_id = request.POST.get('current_store')   # ✅ header-level main store (fallback-এর জন্য রাখা হলো)
            org_id = request.POST.get('org')
            branch_id = request.POST.get('branchs')
            supplier_id = request.POST.get('supplier')

            item_ids = request.POST.getlist('item_id[]')
            return_qtys = request.POST.getlist('return_qty[]')
            batches = request.POST.getlist('item_batchs[]')
            unit_price = request.POST.getlist('unit_prices[]')
            dis_percentage = request.POST.getlist('dis_percentage[]')
            remarks = request.POST.get('remarks')

            # ✅ NEW: row-wise store_id list (prottek item-er jonno alada store)
            row_store_ids = request.POST.getlist('row_store_id[]')

            # ✅ validate parallel lists are same length, noyto zip() row silently skip korbe
            row_lists = {
                'item_id[]': item_ids,
                'return_qty[]': return_qtys,
                'item_batchs[]': batches,
                'unit_prices[]': unit_price,
                'dis_percentage[]': dis_percentage,
                'row_store_id[]': row_store_ids,
            }
            lengths = {name: len(lst) for name, lst in row_lists.items()}
            if len(set(lengths.values())) > 1:
                return JsonResponse(
                    {'errmsg': f'Mismatched row counts in submitted item data: {lengths}'},
                    status=400
                )

            if not row_store_ids:
                return JsonResponse({'errmsg': 'Store information missing for one or more items.'}, status=400)

            created_count = 0

            # ✅ পুরো operation একটা atomic block এ
            with transaction.atomic():

                wo_grn_obj = without_GRN.objects.select_for_update().get(wo_grn_id=wo_grn_id)
                org_obj = organizationlst.objects.get(org_id=org_id)
                branch_obj = branchslist.objects.get(branch_id=branch_id)
                supplier_obj = suppliers.objects.get(supplier_id=supplier_id)

                # ✅ pre-fetch row-wise store instances ekbar e, loop-er bhitor
                # baar baar DB hit na hoy
                unique_store_ids = set(row_store_ids)
                row_store_instances = {}
                for sid in unique_store_ids:
                    try:
                        row_store_instances[sid] = store.objects.get(store_id=sid)
                    except store.DoesNotExist:
                        return JsonResponse({'errmsg': f"Store with ID '{sid}' does not exist."}, status=400)

                for i in range(len(item_ids)):

                    qty = float(return_qtys[i] or 0)

                    # Skip zero qty
                    if qty <= 0:
                        continue

                    item_obj = items.objects.get(item_id=item_ids[i])

                    # ✅ FIX: row-wise store_id[] theke oi row-er nijer store nao,
                    # header-level current_store na
                    row_store_obj = row_store_instances[row_store_ids[i]]

                    # ---------------------------
                    # 1) Save Return Details
                    # ---------------------------

                    # limit: ei GRN e ei item+store e joto receive (approved) hoyeche
                    # tar beshi return hobe na (age limit chilo na; double click e 2 bar minus hoto)
                    # (puraton line e store_id null thakte pare, tai null o dhora holo)
                    rec = without_GRNdtl.objects.filter(
                        Q(store_id=row_store_obj) | Q(store_id__isnull=True),
                        wo_grn_id=wo_grn_obj, item_id=item_obj
                    ).aggregate(q=Sum('wo_grn_qty'), b=Sum('bonus_qty'))
                    received = (float(rec['q'] or 0) + float(rec['b'] or 0)) if wo_grn_obj.is_approved else 0.0
                    ret = grn_return_details.objects.filter(
                        Q(store_id=row_store_obj) | Q(store_id__isnull=True),
                        wo_grn_id=wo_grn_obj, item_id=item_obj
                    ).aggregate(r=Sum('return_qty'), c=Sum('is_cancel_qty'))
                    already = float(ret['r'] or 0) - float(ret['c'] or 0)
                    if qty > received - already + 0.00005:
                        raise ValueError(
                            f"'{item_obj.item_name}': return qty {qty} beshi. "
                            f"Received {received}, already returned {already}.")

                    grn_ret_row = grn_return_details.objects.create(
                        wo_grn_id=wo_grn_obj,
                        id_org=org_obj,
                        branch_id=branch_obj,
                        supplier_id=supplier_obj,
                        store_id=row_store_obj,          # ✅ row-wise store
                        item_id=item_obj,
                        return_qty=qty,
                        item_batch=batches[i],
                        unit_price=unit_price[i],
                        dis_percentage=dis_percentage[i],
                        returned_remarks=remarks,
                        is_returned=True,
                        returned_date=now().strftime("%Y-%m-%d"),
                        is_returned_by=request.user,
                        ss_creator=request.user
                    )

                    # ---------------------------
                    # 2) Update Stock (Atomic) — row-wise store diye
                    # ---------------------------

                    add_movement(item_obj, row_store_obj, -qty,
                                 source_type='GRN_RETURN', source_id=wo_grn_obj.wo_grn_id,
                                 source_line=grn_ret_row.grn_rtndtl_id, action='RETURN', user=request.user)

                    created_count += 1

                # ---------------------------
                # 3) Update GRN Header
                # ---------------------------

                if created_count > 0:
                    wo_grn_obj.is_returned = True
                    wo_grn_obj.is_returned_by = request.user
                    wo_grn_obj.returned_date = now().strftime("%Y-%m-%d")
                    wo_grn_obj.save()

            return JsonResponse({
                'msg': f'{created_count} Item Return Successfully Saved'
            })

        except Exception as e:
            return JsonResponse({
                'errmsg': str(e)
            }, status=500)

    return JsonResponse({'errmsg': 'Invalid Request'}, status=400)