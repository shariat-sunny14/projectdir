import sys
import json
from num2words import num2words
from pickle import FALSE
from datetime import datetime
from django.db.models import Q, Sum, Count, F
from django.db import transaction
from django.db.models import Prefetch
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse, Http404
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.forms.models import model_to_dict
from stock_list.stock_qty import get_available_qty
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from item_pos.invoice_no import resolve_invoice_pk
from item_pos.pos_return import return_values, add_back_to_store, take_back_from_store, refund_if_return_exceeds
from item_pos.pasting import save_invoice_pasting, restore_on_delete, drop_invoice_pasting
from item_setup.models import items
from organizations.models import branchslist, organizationlst
from stock_list.models import in_stock
from stock_list.stock_service import sync_line
from stock_list.models import stock_movement

from store_setup.models import store
from drivers_setup.models import drivers_list
from registrations.models import in_registrations
from deliver_chalan.models import delivery_Chalan_list, delivery_Chalandtl_list
from deliver_chalan.chalan_sync import delivery_info, apply_returns, drop_empty_chalans, due_delete_block_msg
from supplier_setup.models import suppliers
from others_setup.models import item_uom
from user_setup.models import access_list
from django.contrib.auth import get_user_model
User = get_user_model()


def _stock_left_at_sale(invoice):
    """True when this bill's stock left the store at sale (grocery / pharmacy), False when it leaves
    by delivery chalan (board / sanitary / default). Post order update must then fix the stock itself."""
    if stock_movement.objects.filter(source_type='POS_SALE', source_id=invoice.inv_id).exists():
        return True
    if delivery_Chalandtl_list.objects.filter(invdtl_id__inv_id=invoice).exists():
        return False
    try:
        from bill_templates.models import in_apps_templates
        with transaction.atomic():  # savepoint: a failed lookup must not break the outer transaction
            tpl = in_apps_templates.objects.filter(org_id=invoice.org_id_id).values_list('billing_temp', flat=True).first()
    except Exception:
        tpl = None
    return (tpl or '').split('/', 1)[0] in ('grocery_store', 'pharmacy_store')


def _branch_block_message(user, invoice):
    """None when the user may open / update this invoice on Post Order Update, else why not.
    Only users of the invoice's own branch, plus admins (is_admin) and superusers, may change it.
    A user with no branch (organization level) may change any branch of the organization."""
    if user.is_superuser:
        return None
    inv_org = invoice.org_id_id
    if getattr(user, 'org_id', None) and inv_org and str(user.org_id) != str(inv_org):
        return 'This invoice belongs to another organization. You can not update it.'
    if getattr(user, 'is_admin', False):
        return None
    user_branch = getattr(user, 'branch_id', None)
    inv_branch = invoice.branch_id_id
    if user_branch and inv_branch and str(user_branch) != str(inv_branch):
        bname = invoice.branch_id.branch_name if invoice.branch_id else 'another branch'
        return 'This invoice belongs to %s. Only that branch (or an admin) can update it.' % bname
    return None


# Create your views here.
@login_required()
def postOrderUpdateManageAPI(request):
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

    return render(request, 'post_order_update/post_order_update.html', context)


@login_required()
def getPostorderUpdateInvoiceDtlsAPI(request):
    # the search box sends inv_no (an old inv_id still works)
    inv_id = resolve_invoice_pk(request.GET.get('inv_id'))
    if not inv_id:
        return JsonResponse({'status': 'unsuccess', 'errmsg': 'Invoice not found'})

    try:
        user = request.user
        
        # Check if the invoice exists
        if not invoice_list.objects.filter(inv_id=inv_id).exists():
            return JsonResponse({'status': 'unsuccess', 'errmsg': 'Invoice not found'})
        
        invoice = invoice_list.objects.get(inv_id=inv_id)
        
        # --- Organization/Branch access check: own branch + admins only ---
        block = _branch_block_message(user, invoice)
        if block:
            return JsonResponse({'success': False, 'status': 'unsuccess', 'errmsg': block})
        invoice_org_id = invoice.org_id.org_id if invoice.org_id else None
        invoice_branch_id = invoice.branch_id.branch_id if invoice.branch_id else None
        
        # if user.org_id != invoice_org_id or user.branch_id != invoice_branch_id:
        #     resp = {
        #         'status': 'unsuccess',
        #         'errmsg': 'এই ইনভয়েসটি আপনার প্রতিষ্ঠান বা শাখার আওতাধীন নয়। তাই আপনি এটি অ্যাক্সেস করতে পারবেন না।'
        #     }
        #     return JsonResponse(resp)
        # --- End of Organization/Branch access check ---
        
        # sold rows first, then item-return rows (shown ticked "R" on the page)
        invoice_details = invoicedtl_list.objects.filter(inv_id=inv_id).order_by('is_return', 'invdtl_id')
        payment_details = payment_list.objects.filter(inv_id=inv_id)
        # minus rows are carrying cost refunds (Refund tab): not edited here
        carrying_details = rent_others_exps.objects.filter(inv_id=inv_id, other_exps_amt__gte=0)
        
        # Cash point for item search: the bill's own one; an old bill may have none, so fall back to the
        # store its lines were sold from, then to the first active store of the bill's branch.
        pou_cp = invoice.cash_point
        if pou_cp is None:
            first_line = invoice_details.filter(store_id__isnull=False).select_related('store_id').first()
            pou_cp = first_line.store_id if first_line else None
        if pou_cp is None and invoice.branch_id_id:
            pou_cp = store.objects.filter(branch_id=invoice.branch_id_id, is_active=True).order_by('store_id').first()

        # Invoice header details
        invoice_data = {
            'inv_id': invoice.inv_id,
            'inv_no': invoice.inv_no or str(invoice.inv_id),
            'invoice_date': invoice.invoice_date,
            'supplier_id': invoice.supplier_id.supplier_id if invoice.supplier_id and invoice.supplier_id.supplier_id else '',
            'reg_id': invoice.reg_id.reg_id if invoice.reg_id and invoice.reg_id.reg_id else '',
            'client_no': invoice.supplier_id.supplier_no if invoice.supplier_id and invoice.supplier_id.supplier_no else '',
            'client_name': invoice.supplier_id.supplier_name if invoice.supplier_id and invoice.supplier_id.supplier_name else '',
            'contact': invoice.supplier_id.phone if invoice.supplier_id and invoice.supplier_id.phone else '',
            'client_address': invoice.supplier_id.address if invoice.supplier_id and invoice.supplier_id.address else '',
            'org_id': invoice.org_id.org_id if invoice.org_id and invoice.org_id.org_id else '',
            'cash_point': pou_cp.store_id if pou_cp and pou_cp.store_id else '',
            # the bill's own cash point: shown even when it is not one of the user's (another branch's bill)
            'cash_point_name': (pou_cp.store_name or str(pou_cp.store_id)) if pou_cp else '',
            'customer_name': invoice.customer_name,
            'road_no': invoice.road_no,
            'address': invoice.address,
            'remarks': invoice.remarks,
            'branchs': invoice.branch_id.branch_id if invoice.branch_id and invoice.branch_id.branch_id else '',
            'gender': invoice.gender,
            'mobile_number': invoice.mobile_number,
            'area': invoice.area,
            'driver_id': invoice.driver_id.driver_id if invoice.driver_id and invoice.driver_id.driver_id else '',
            'driver_name': invoice.driver_name,
            'driver_mobile': invoice.driver_mobile,
            'emergency_person': invoice.emergency_person,
            'emergency_phone': invoice.emergency_phone,
            'house_no': invoice.house_no,
            'sector_no': invoice.sector_no,
            'side_office_factory': invoice.side_office_factory,
            'floor_no': invoice.floor_no,
            'order_no': invoice.order_no,
            'is_general_bill': invoice.is_general_bill,
            'is_b2b_clients': invoice.is_b2b_clients,
            'is_non_register': invoice.is_non_register,
            'is_register': invoice.is_register,
            'is_carrcost_notapp': invoice.is_carrcost_notapp,
            'is_modified_item': invoice.is_modified_item,
        }

        # Invoice detail lines
        invoice_details_data = []
        # delivered item: page e badge + "Delivery Ferot" modal er jonno chalan line gulo
        deli_map = delivery_info([d.invdtl_id for d in invoice_details if not d.is_return])
        due_lock_msg = due_delete_block_msg(invoice, user) if deli_map else None
        total_gross_disc = 0
        total_vat_tax = 0
        grand_sales_rates = 0
        grand_vat_tax_amt = 0
        tota_can_qty = 0

        for detail in invoice_details:

            can_qty = detail.is_cancel_qty
            tota_can_qty += can_qty

            if tota_can_qty > 0:
                return JsonResponse({'success': False, 'errmsg': 'Not Allow!. This Invoice / Invoice Item Already Canceled.'})
            
            gross_disc = detail.gross_dis
            total_gross_disc += round(gross_disc, 1)

            total_qty = detail.qty - detail.is_cancel_qty

            total_sales_rates = (detail.sales_rate * total_qty) - detail.item_w_dis
            grand_sales_rates += round(total_sales_rates, 0)

            vat_tax = detail.gross_vat_tax
            total_vat_tax += round(vat_tax, 0)

            grand_vat_tax = total_vat_tax * 100
            grand_vat_tax = round(grand_vat_tax, 0)

            if grand_sales_rates != 0:
                grand_vat_tax_amt = (grand_vat_tax / grand_sales_rates)

            item_modify = detail.inv_id.is_modified_item

            if item_modify:
                item_name = detail.item_name if detail.item_name else ''
            else:
                item_name = detail.item_id.item_name if detail.item_id and detail.item_id.item_name else ''

            available_qty = get_available_qty(detail.item_id.item_id, detail.store_id.store_id, detail.item_id.org_id.org_id)
            invoice_details_data.append({
                'invdtl_id': detail.invdtl_id,
                'item_id': detail.item_id.item_id,
                're_order_qty': detail.item_id.re_order_qty,
                'store_id': detail.store_id.store_id,
                'item_no': detail.item_id.item_no if detail.item_id and detail.item_id.item_no else '',
                'item_name': item_name,
                'item_type': detail.item_id.type_id.type_name if detail.item_id and detail.item_id.type_id.type_name else '',
                # the UOM picked on the bill row (billing saves it); old rows without one show the item's own UOM
                'item_uom': (detail.item_uom_id.item_uom_name if detail.item_uom_id_id and detail.item_uom_id
                             else (detail.item_id.item_uom_id.item_uom_name if detail.item_id and detail.item_id.item_uom_id else '')),
                'item_uom_id': (detail.item_uom_id_id if detail.item_uom_id_id
                                else (detail.item_id.item_uom_id_id if detail.item_id else None)),
                'item_supplier': detail.item_id.supplier_id.supplier_name if detail.item_id.supplier_id and detail.item_id.supplier_id.supplier_name else '',
                'extended_stock': detail.item_id.extended_stock if detail.item_id and detail.item_id.extended_stock else 0,
                'stock_qty': available_qty,
                # return rows are saved with a minus qty / discount; the page shows them as plus numbers
                'sales_qty': abs(detail.qty) if detail.is_return else detail.qty,
                'is_cancel_qty': detail.is_cancel_qty,
                'item_price': detail.sales_rate,
                'item_w_dis': abs(detail.item_w_dis) if detail.is_return else detail.item_w_dis,
                'gross_dis': detail.gross_dis,
                'is_return': detail.is_return,
                'total_gross_disc': total_gross_disc,
                'gross_vat_tax': detail.gross_vat_tax,
                'grand_vat_tax_amt': grand_vat_tax_amt,
                'delivered_qty': (deli_map.get(detail.invdtl_id) or {}).get('delivered', 0),
                'deliveries': (deli_map.get(detail.invdtl_id) or {}).get('lines', []),
            })
        
        payment_details_data = []

        # Aggregate the sums of payments based on collection modes
        collection_amt = payment_details.filter(collection_mode="1").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        due_collection_amt = payment_details.filter(collection_mode="2").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_collection_amt = payment_details.filter(collection_mode="4").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        refund_amt = payment_details.filter(collection_mode="3").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0

        # Calculate the total payment amount for each payment record (less money paid back, e.g. item return refund)
        total_payment_amt = collection_amt + due_collection_amt + adjust_collection_amt - refund_amt

        for payment in payment_details:
            payment_details_data.append({
                'pay_id': payment.pay_id,
                'pay_amt': total_payment_amt,  # Use the total sum for all payments
            })

        carrying_details_data = []

        for carrying in carrying_details:
            carrying_details_data.append({
                'other_exps_id': carrying.other_exps_id,
                'is_seller': carrying.is_seller,
                'is_buyer': carrying.is_buyer,
                'other_exps_amt': carrying.other_exps_amt,
            })

        return JsonResponse({
            'invoice': invoice_data,
            'details': invoice_details_data,
            'payments': payment_details_data,
            'carryings': carrying_details_data,
            'due_lock_msg': due_lock_msg or '',
            'success': True
        })

    except invoice_list.DoesNotExist:
        return JsonResponse({'error': 'Invoice not found'}, status=404)
    

@login_required()
def updateSavePosBillAPI(request):
    resp = {'status': 'failed', 'errmsg': 'Update Failed'}
    data = request.POST

    inv_id = resolve_invoice_pk(data.get('inv_id'))  # hidden field holds inv_id; inv_no also accepted
    cash_point = data.get('cash_point')
    org_id = data.get('org')
    branch_id = data.get('branchs')
    supplier_id = data.get('supplier_id')
    reg_id = data.get('reg_id')
    driver_id = data.get('driver_id')
    driver_name = data.get('driver_name')
    driver_mobile = data.get('driver_mobile')
    general_bill = data.get('general_bill', False)
    b2b_clients = data.get('b2b_clients', False)
    non_register = data.get('non_register', False)
    register = data.get('register', False)
    seller = data.get('seller', False)
    buyer = data.get('buyer', False)
    notapp_carr_cost = data.get('notapp_carr_cost', False)
    is_modified_items = data.get('is_modified_items', False)
    other_exps_amt = data.get('rent_other_expense', '').strip()

    try:
        with transaction.atomic():
            # Fetch related instances
            organization_instance = organizationlst.objects.filter(org_id=org_id).first() if str(org_id or '').strip().isdigit() else None
            branch_instance = branchslist.objects.filter(branch_id=branch_id).first() if str(branch_id or '').strip().isdigit() else None
            if organization_instance is None or branch_instance is None:
                raise ValueError('Organization / Branch of the bill not found. Please search the invoice again (Details) and update.')
            # Cash Point: the page lists only the user's own cash points, so for another branch's bill (or a user with no
            # cash point) it came empty and store.get() failed -> "Update Failed". It is checked after the invoice is read.
            cash_point_instance = store.objects.filter(store_id=cash_point).first() if str(cash_point or '').strip().isdigit() else None

            if supplier_id:
                suppliers_instance = suppliers.objects.get(supplier_id=supplier_id)
            else:
                suppliers_instance = None
            
            if reg_id:
                reg_instance = in_registrations.objects.get(reg_id=reg_id)
            else:
                reg_instance = None

            if driver_id:
                drivers_instance = drivers_list.objects.get(driver_id=driver_id)
            else:
                drivers_instance = None

            # Check if inv_id exists, update if it does, otherwise return an error
            if inv_id:
                try:
                    # locked: 2 update ek shathe ashle ekta ekta kore cholbe
                    invoice = invoice_list.objects.select_for_update().get(inv_id=inv_id)
                except invoice_list.DoesNotExist:
                    resp['errmsg'] = 'Invoice Not Found!'
                    return JsonResponse(resp)
                block = _branch_block_message(request.user, invoice)
                if block:
                    resp['errmsg'] = block   # nothing saved yet
                    return JsonResponse(resp)
                stock_at_sale = _stock_left_at_sale(invoice)

                # "Delivery Ferot" modal: user je chalan line theke je qty ferot dite boleche (automatic kichu na)
                try:
                    chalan_returns = json.loads(data.get('chalan_returns') or '[]')
                except ValueError:
                    raise ValueError('Delivery ferot er data thik nei. Page reload kore abar korun.')
                chalan_return_msgs = apply_returns(invoice, chalan_returns, request.user) if chalan_returns else []
                deli_map = delivery_info(list(invoicedtl_list.objects.filter(inv_id=invoice, is_return=False)
                                              .values_list('invdtl_id', flat=True)))

                # post order update keeps the bill's own cash point when the page sends none, or one of another branch
                cp_branch = cash_point_instance.branch_id_id if cash_point_instance else None
                if cash_point_instance is None or (cp_branch and cp_branch != branch_instance.branch_id):
                    cash_point_instance = invoice.cash_point
                
                # Try to fetch the chalan, skip if not found
                # try:
                #     chalan = delivery_Chalan_list.objects.get(inv_id=inv_id)
                # except delivery_Chalan_list.DoesNotExist:
                #     chalan = None  # Proceed without blocking if not found
                
                # Update existing invoice
                invoice.org_id = organization_instance
                invoice.branch_id = branch_instance
                invoice.supplier_id = suppliers_instance
                invoice.reg_id = reg_instance
                invoice.driver_id = drivers_instance
                invoice.driver_name = driver_name
                invoice.driver_mobile = driver_mobile
                invoice.cash_point = cash_point_instance
                invoice.is_general_bill = general_bill
                invoice.is_b2b_clients = b2b_clients
                invoice.is_non_register = non_register
                invoice.is_register = register
                invoice.is_carrcost_notapp = notapp_carr_cost
                invoice.is_modified_item = is_modified_items
                invoice.is_update = True
                invoice.customer_name = data['customer_name']
                invoice.gender = data.get('gender', '')
                invoice.mobile_number = data['mobile_number']
                invoice.house_no = data['house_no']
                invoice.road_no = data['road_no']
                invoice.sector_no = data['sector_no']
                invoice.side_office_factory = data['side_off_factory']
                invoice.area = data['area']
                invoice.floor_no = data['floor_no']
                invoice.order_no = data['order_no']
                invoice.address = data['address']
                invoice.emergency_person = data['emergency_person']
                invoice.emergency_phone = data['emergency_phone']
                invoice.remarks = data['remarks']
                invoice.ss_modifier = request.user
                invoice.save()

                invoice_id = invoice.inv_id
                is_carrcost_notapp = invoice.is_carrcost_notapp

                # delivery_Chalan_list modify # Update Chalan if found
                # if chalan:
                #     chalan.is_modified_item = is_modified_items
                #     chalan.ss_modifier = request.user
                #     chalan.save()

                # Process invoicedtl_list and in_stock models
                item_data = list(zip(
                    request.POST.getlist('item_id[]'),
                    request.POST.getlist('store_id[]'),
                    request.POST.getlist('sales_qty[]'),
                    request.POST.getlist('item_price[]'),
                    request.POST.getlist('item_w_dis[]'),
                    request.POST.getlist('gross_dis[]'),
                    request.POST.getlist('gross_vat_tax[]'),
                    request.POST.getlist('item_names[]'),
                ))

                # ---- item return rows: the page sends one is_return[] per row
                return_flags = request.POST.getlist('is_return[]')
                old_returns = list(invoicedtl_list.objects.filter(inv_id=invoice, is_return=True))
                if len(return_flags) != len(item_data):
                    if old_returns:
                        raise ValueError('This bill has return items. Please reload the page (Ctrl+F5) and update again.')
                    return_flags = ['0'] * len(item_data)
                return_flags = [str(f).strip() == '1' for f in return_flags]

                # ---- row UOM (select on each row, like billing). An old open page sends none -> UOM is left as it is
                uom_ids = request.POST.getlist('item_uoms[]')
                if len(uom_ids) != len(item_data):
                    uom_ids = [''] * len(item_data)
                _uom_cache = {}

                def _row_uom(uid):
                    uid = str(uid or '').strip()
                    if not uid.isdigit():
                        return None
                    if uid not in _uom_cache:
                        _uom_cache[uid] = item_uom.objects.filter(item_uom_id=int(uid)).first()
                    return _uom_cache[uid]

                # the return rows are saved fresh from the page: first undo the old ones (stock back out of their store)
                for old_ret in old_returns:
                    take_back_from_store(old_ret.item_id, old_ret.store_id, old_ret.qty,
                                         source_id=invoice.inv_id, source_line=old_ret.invdtl_id, user=request.user)
                    old_ret.delete()

                chalan_pending_msgs = []
                for row_no, (item_id, store_id, qty, price, w_dis, dis, vat_tax, item_name) in enumerate(item_data):
                    item_instance = items.objects.get(item_id=item_id)
                    store_instance = store.objects.get(store_id=store_id)
                    uom_instance = _row_uom(uom_ids[row_no])

                    if return_flags[row_no]:
                        ret_qty, ret_dis = return_values(qty, w_dis)
                        if ret_qty == 0:
                            continue
                        ret_row = invoicedtl_list.objects.create(
                            inv_id=invoice,
                            item_id=item_instance,
                            store_id=store_instance,
                            item_name=item_name if is_modified_items == "1" else None,
                            qty=ret_qty,
                            sales_rate=price,
                            purchase_rate=float(item_instance.purchase_price) if item_instance.purchase_price else 0,
                            item_w_dis=ret_dis,
                            gross_dis=0,
                            gross_vat_tax=0,
                            is_return=True,
                            item_uom_id=uom_instance or item_instance.item_uom_id,
                            ss_creator=request.user,
                            ss_modifier=request.user,
                        )
                        add_back_to_store(item_instance, store_instance, ret_qty, organization_instance,
                                          source_id=invoice.inv_id, source_line=ret_row.invdtl_id, user=request.user)
                        continue

                    # Check if 'is_modified_items' is set and if the item_name is not empty or None
                    if is_modified_items == "1":
                        itemName = item_name  # Use the provided item name if it's valid
                    else:
                        itemName = None  # Save as NULL if the item name is not provided or empty

                    qty = float(qty) # if '.' in qty else int(qty)

                    # Get or create the invoice detail
                    inv_detail, created = invoicedtl_list.objects.get_or_create(
                        inv_id=invoice,
                        item_id=item_instance,
                        store_id=store_instance,
                        is_return=False,
                    )

                    # # Adjust stock **only if updating an existing record**
                    # if not created:
                    #     # Existing record: Adjust stock based on quantity difference
                    #     previous_qty = inv_detail.qty

                    #     if previous_qty > qty:
                    #         total_qty = previous_qty - qty
                    #         # Increase stock
                    #         in_stock.objects.filter(item_id=item_instance, store_id=store_instance).update(
                    #             stock_qty=F('stock_qty') + total_qty
                    #         )
                    #     elif previous_qty < qty:
                    #         total_qty = qty - previous_qty
                    #         # Decrease stock
                    #         in_stock.objects.filter(item_id=item_instance, store_id=store_instance).update(
                    #             stock_qty=F('stock_qty') - total_qty
                    #         )

                    # delivered row: qty delivered er niche namano / UOM change kora jabe na (age Delivery Ferot)
                    row_deli = 0.0 if created else (deli_map.get(inv_detail.invdtl_id) or {}).get('delivered', 0)
                    if row_deli > 0:
                        row_label = item_instance.item_name or item_instance.item_no or str(item_instance.item_id)
                        if qty < row_deli - 0.0001:
                            raise ValueError('%s: delivered %s, qty %s. Age "Delivery Ferot" e %s qty ferot din.' % (
                                row_label, '{:g}'.format(row_deli), '{:g}'.format(qty), '{:g}'.format(round(row_deli - qty, 4))))
                        if uom_instance is not None and inv_detail.item_uom_id_id and uom_instance.pk != inv_detail.item_uom_id_id:
                            old_uom_name = inv_detail.item_uom_id.item_uom_name if inv_detail.item_uom_id else ''
                            if (uom_instance.item_uom_name or '') != (old_uom_name or ''):
                                raise ValueError('%s: delivery hoye geche, tai UOM change kora jabe na.' % row_label)
                            uom_instance = None   # same name (list e onno id): delivered row er UOM jemon ache temon thakbe
                        if qty > row_deli + 0.0001:
                            chalan_pending_msgs.append('%s: %s pending' % (row_label, '{:g}'.format(round(qty - row_deli, 4))))

                    # grocery / pharmacy bill: stock left at sale, so a qty change / new row must move stock now
                    # (age kichui hoto na -> post order update er por stock vul thakto)
                    if stock_at_sale:
                        old_net = float(inv_detail.qty or 0) - float(inv_detail.is_cancel_qty or 0)
                        new_net = max(qty - float(inv_detail.is_cancel_qty or 0), 0.0)
                        sync_line(item_instance, store_instance, -new_net,
                                  source_type='POS_SALE', source_id=invoice.inv_id, source_line=inv_detail.invdtl_id,
                                  action='EDIT', legacy_qty=(None if created else -old_net),
                                  user=request.user, org=organization_instance)

                    # Update or create the invoice detail with new data
                    inv_detail.item_name = itemName
                    inv_detail.qty = qty
                    inv_detail.sales_rate = price
                    if created or not inv_detail.purchase_rate:
                        # a row added on Post Order Update had no purchase price -> its cost was 0 in Profit & Loss
                        inv_detail.purchase_rate = float(item_instance.purchase_price) if item_instance.purchase_price else 0
                    inv_detail.item_w_dis = w_dis
                    inv_detail.gross_dis = dis
                    inv_detail.gross_vat_tax = vat_tax
                    if uom_instance is not None:
                        inv_detail.item_uom_id = uom_instance
                    elif created and not inv_detail.item_uom_id_id:
                        inv_detail.item_uom_id = item_instance.item_uom_id
                    inv_detail.ss_modifier = request.user
                    inv_detail.save()

                # pasting rows: their component list (pasting_data[]); rolls the update back on a bad list
                save_invoice_pasting(invoice, request.POST, request.user)

                # Handle rent_others_exps model
                # Logic to handle rent_others_exps based on notapp_carr_cost value
                if notapp_carr_cost == "1":
                    # Delete rent_others_exps record if notapp_carr_cost is 1
                    # carrying cost refunds already paid out (minus rows) stay
                    rent_others_exps.objects.filter(inv_id=invoice, other_exps_amt__gte=0).delete()
                    resp['msg'] = 'Carrying Cost record deleted as not applicable.'
                else:
                    # Check if both seller and buyer are False/0
                    if not seller and not buyer:
                        # raise (not return): a return here kept the half-saved bill (header + items) without its carrying cost
                        raise ValueError('Carrying Cost Mode (Buyer / Seller) not selected. Please select the Carrying Cost Mode.')
        
                    # Delete rent_others_exps record if exists to avoid duplicates
                    # (carrying cost refunds already paid out, the minus rows, stay)
                    rent_others_exps.objects.filter(inv_id=invoice, other_exps_amt__gte=0).delete()
                    # Create the rent_others_exps new record
                    rent_others_exps.objects.create(
                        inv_id=invoice,
                        org_id=organization_instance,
                        branch_id=branch_instance,
                        is_seller=seller,
                        is_buyer=buyer,
                        is_carrying_cost=True,
                        other_exps_reason='Carrying + Lifting Cost',
                        other_exps_amt=other_exps_amt or 0,
                        ss_creator=request.user,
                        ss_modifier=request.user,
                    )
                    resp['msg'] = 'Carrying Cost Updated Successfully'

                # return now bigger than what is left to pay: pay the difference back in cash (Refund)
                resp['refund_amt'] = refund_if_return_exceeds(invoice, request.user, organization_instance, branch_instance)

                resp['chalan_returned'] = chalan_return_msgs
                resp['chalan_pending'] = chalan_pending_msgs
                resp['status'] = 'success'
                resp['invoice_id'] = invoice_id
                resp['invoice_no'] = invoice.inv_no
                resp['is_carrcost_notapp'] = is_carrcost_notapp
            else:
                # inv_id is not provided or invalid, return an error without creating a new invoice
                resp['errmsg'] = resp['msg'] = 'Invoice ID is missing or invalid! Please search the invoice again (Details).'
                return JsonResponse(resp)

    except Exception as e:
        # show the real reason on the page (it only showed "Update Failed" before)
        resp.pop('msg', None)
        resp['errmsg'] = 'Update Failed: %s' % (str(e) or e.__class__.__name__)
        print('post order update error (inv %s):' % data.get('inv_id'), repr(e))

    return JsonResponse(resp)



class _DueLocked(Exception):
    pass


@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def deleteItemInvoiceDtlsAPI(request, invdtl_id):
    if request.method == 'DELETE':
        try:
            # Get the invoicedtl_list instance using invdtl_id
            invoice_DtlID = invoicedtl_list.objects.get(invdtl_id=invdtl_id)

            block = _branch_block_message(request.user, invoice_DtlID.inv_id)
            if block:
                return JsonResponse({'success': False, 'errmsg': block})

            # Check if the invoice item is already cancelled
            if invoice_DtlID.is_cancel_qty > 0:  # or use a specific value comparison as needed
                return JsonResponse({'success': False, 'errmsg': 'Not Allowed! This Invoice / Invoice Item is already cancelled.'})

            # item return row: take the returned qty back out of the store it was added to, then delete
            if invoice_DtlID.is_return:
                with transaction.atomic():
                    take_back_from_store(invoice_DtlID.item_id, invoice_DtlID.store_id, invoice_DtlID.qty,
                                         source_id=invoice_DtlID.inv_id_id, source_line=invoice_DtlID.invdtl_id, user=request.user)
                    invoice_DtlID.delete()
                return JsonResponse({'success': True, 'msg': 'Return item removed'})

            # Get all the matching chalan details
            with transaction.atomic():
                # grocery / pharmacy bill row: its stock left at sale, so deleting the row gives it back
                if _stock_left_at_sale(invoice_DtlID.inv_id):
                    net = float(invoice_DtlID.qty or 0) - float(invoice_DtlID.is_cancel_qty or 0)
                    sync_line(invoice_DtlID.item_id, invoice_DtlID.store_id, 0,
                              source_type='POS_SALE', source_id=invoice_DtlID.inv_id_id,
                              source_line=invoice_DtlID.invdtl_id, action='DELETE',
                              legacy_qty=-net, user=request.user)
                # Get all the matching chalan details (locked: two deletes at once wait for each other)
                chalan_DtlIDs = list(delivery_Chalandtl_list.objects.select_for_update().filter(invdtl_id=invdtl_id))
                if chalan_DtlIDs:
                    lock_msg = due_delete_block_msg(invoice_DtlID.inv_id, request.user)
                    if lock_msg:
                        raise _DueLocked(lock_msg)
                touched_chalans = [c.chalan_id_id for c in chalan_DtlIDs]

                for chalan_DtlID in chalan_DtlIDs:
                    total_delivered_qty = float(chalan_DtlID.deliver_qty or 0) - float(chalan_DtlID.is_cancel_qty or 0)
                    # pasting delivery: its components go back to their stores (the pasting item never left stock)
                    if not restore_on_delete(chalan_DtlID):
                        # this chalan row must now have moved 0: what is still out comes back
                        sync_line(chalan_DtlID.item_id, chalan_DtlID.deliver_store, 0,
                                  source_type='CHALAN', source_id=chalan_DtlID.chalan_id_id,
                                  source_line=chalan_DtlID.chanaldtl_id, action='DELETE',
                                  legacy_qty=-total_delivered_qty, user=request.user)
                    chalan_DtlID.delete()

                drop_invoice_pasting(invoice_DtlID)
                invoice_DtlID.delete()
                # chalan e ar kono line na thakle chalan header o delete
                drop_empty_chalans(touched_chalans)

            msg = 'Successfully deleted'
            if chalan_DtlIDs:
                msg += ' (delivery store e ferot geche)'
            return JsonResponse({'success': True, 'msg': msg})
        except _DueLocked as e:
            return JsonResponse({'success': False, 'due_blocked': True, 'errmsg': str(e)})
        except invoicedtl_list.DoesNotExist:
            return JsonResponse({'success': False, 'errmsg': f'item invoice dtl id {invdtl_id} not found.'})
        except Exception as e:
            return JsonResponse({'success': False, 'errmsg': f'Error occurred while deleting: {str(e)}'})
    return JsonResponse({'success': False, 'errmsg': 'Invalid request method.'})