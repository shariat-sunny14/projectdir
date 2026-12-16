import os
import sys
import json
import math
from django.conf import settings
from num2words import num2words
from pickle import FALSE
from datetime import datetime
from django.db.models import Q, F, Sum, Count
from django.db import transaction
from django.db.models import Prefetch
from django.template import TemplateDoesNotExist
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse, Http404
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.forms.models import model_to_dict
from deliver_chalan.models import delivery_Chalandtl_list
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps, reward_points
from item_pos.invoice_no import resolve_invoice_pk
from item_pos.pasting import restore_on_cancel, delivered_stores_of
from item_setup.models import items
from stock_list.models import in_stock
from stock_list.stock_service import sync_line
from store_setup.models import store
from bank_statement.models import cash_on_hands
from organizations.models import branchslist, organizationlst
from bill_templates.models import in_apps_templates
from registrations.models import in_registrations
from user_setup.models import access_list
from django.contrib.auth import get_user_model
User = get_user_model()


def template_exists(template_name):
    # Check if the template file exists in the templates directory
    template_path = os.path.join(settings.TEMPLATES[0]['DIRS'][0], template_name)
    return os.path.isfile(template_path)

@login_required()
def dueRefundManageAPI(request):
    user = request.user

    # Fetch the corresponding templates for all matching org_ids
    apps_temps = in_apps_templates.objects.filter(org_id=user.org_id)
    
    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()

    # Accounts > Cash Points: the cash points this user may use for Collection (due collection / refund / cancel)
    fa_cps, fa_cp_chosen = [], request.COOKIES.get('fa_cp', '')
    try:
        from finance_accounts.cashdesk import user_cash_points, branch_uses_cash_points
        if user.branch_id and branch_uses_cash_points(user.branch_id):
            fa_cps = user_cash_points(user, user.branch_id, 'COLLECTION')
    except Exception:
        fa_cps = []

    # Prepare the context data for each org_id
    context = {
        'templates': [],
        'billingBtn_access': billingBtn_access,
        'fa_cash_points': fa_cps,
        'fa_cp_chosen': fa_cp_chosen
    }

    # Iterate over each template associated with an org_id
    for temp in apps_temps:
        invCantemps = (
            f'cancel_refund_due_collections/{temp.inv_can_temp}.html'
            if temp.inv_can_temp and template_exists(f'cancel_refund_due_collections/{temp.inv_can_temp}.html')
            else 'cancel_refund_due_collections/defaults_can_refund_due.html'
        )
        itemCantemps = (
            f'cancel_refund_due_collections/{temp.item_can_temp}.html'
            if temp.item_can_temp and template_exists(f'cancel_refund_due_collections/{temp.item_can_temp}.html')
            else 'cancel_refund_due_collections/defaults_can_refund_due.html'
        )
        refundtemps = (
            f'cancel_refund_due_collections/{temp.refund_coll_temp}.html'
            if temp.refund_coll_temp and template_exists(f'cancel_refund_due_collections/{temp.refund_coll_temp}.html')
            else 'cancel_refund_due_collections/defaults_can_refund_due.html'
        )
        dueColltemps = (
            f'cancel_refund_due_collections/{temp.due_coll_temp}.html'
            if temp.due_coll_temp and template_exists(f'cancel_refund_due_collections/{temp.due_coll_temp}.html')
            else 'cancel_refund_due_collections/defaults_can_refund_due.html'
        )

        # Add each template set to the context list
        context['templates'].append({
            'org_id': temp.org_id,
            'invCantemps': invCantemps,
            'itemCantemps': itemCantemps,
            'refundtemps': refundtemps,
            'dueColltemps': dueColltemps,
        })

    return render(request, 'cancel_refund_due_collections/can_due_refund_manager.html', context)

# ============================================= invoice cancel =============================================
# Invoice cancel data view
@login_required()
def invoiceCancelDetailsAPI(request, inv_id):
   
    try:
        # the search box sends inv_no (old inv_id still accepted)
        inv_id = resolve_invoice_pk(inv_id) or 0
        user = request.user
        # Retrieve the invoice based on inv_id or return a 404 error if not found
        invoice = get_object_or_404(invoice_list, inv_id=inv_id)
        
        # --- Organization/Branch access check ---
        invoice_org_id = invoice.org_id.org_id if invoice.org_id else None
        invoice_branch_id = invoice.branch_id.branch_id if invoice.branch_id else None

        if user.org_id != invoice_org_id or user.branch_id != invoice_branch_id:
            resp = {
                'success': False,
                'msg': 'এই ইনভয়েসটি আপনার প্রতিষ্ঠান বা শাখার আওতাধীন নয়। তাই আপনি এটি অ্যাক্সেস করতে পারবেন না।'
            }
            return JsonResponse(resp)

        # Retrieve the related invoicedtl data based on inv_id
        invoicedtl_data = invoicedtl_list.objects.filter(inv_id=inv_id)

        # Retrieve payments related to the invoice
        payments = payment_list.objects.filter(inv_id=invoice)
        # carrying cost buyer wise
        carrying_cost = rent_others_exps.objects.filter(inv_id=invoice)
        
        delivery_qs = delivery_Chalandtl_list.objects.filter(
            inv_id=invoice
        ).select_related(
            'chalan_id',
            'invdtl_id',
            'item_id',
            'deliver_store',
            'item_id__type_id'
        )

        # Initialize lists to store invoicedtl data, invoice data, and payments amounts
        invoicedtl_items = []
        invoice_items = []
        payments_amt = {}
        delivery_dtls = []

        grand_total_bill = 0
        grand_cancel_bill = 0
        grand_cancel_vat = 0
        grand_cancel_gross_dis = 0
        total_vat_tax = 0
        total_gross_dis = 0
        total_seller_carrying = 0
        total_buyer_carrying = 0
        adjust_refund_amt = 0
        
        for carrying in carrying_cost:
            if carrying.is_seller==True:
                total_seller_carrying += carrying.other_exps_amt
            if carrying.is_buyer==True:
                total_buyer_carrying += carrying.other_exps_amt

        # Create a list of dictionaries containing invoicedtl data
        for item in invoicedtl_data:
            cancel_item_w_dis = (item.item_w_dis / item.qty) * item.is_cancel_qty

            total_bill = (item.sales_rate * item.qty) - item.item_w_dis
            cancel_bill = (item.sales_rate * item.is_cancel_qty) - cancel_item_w_dis
            cancel_vat = (item.gross_vat_tax / item.qty) * item.is_cancel_qty
            cancel_gross_dis = (item.gross_dis / item.qty) * item.is_cancel_qty

            total_vat_tax += item.gross_vat_tax
            total_gross_dis += item.gross_dis

            invoicedtl_items.append({
                'invdtl_id': item.invdtl_id,
                'item_no': item.item_id.item_no,
                'item_name': item.item_id.item_name + (' (Return)' if item.is_return else ''),
                'is_return': item.is_return,
                'item_type': item.item_id.type_id.type_name,
                # 'batch': item.stock_id.item_batch,
                'item_w_dis': item.item_w_dis,
                'gross_dis': item.gross_dis,
                'vat_tax': item.gross_vat_tax,
                'sales_rate': item.sales_rate,
                'qty': item.qty,
                'canncelled_qty': item.is_cancel_qty,
                'cancel_reason': item.cancel_reason,
                'total_bill': total_bill,
                'total_dis': item.gross_dis,
                'cancel_bill': cancel_bill,
                'cancel_vat': cancel_vat,
                'cancel_gross_dis': cancel_gross_dis,
                'total_seller_carrying': total_seller_carrying,
                'total_buyer_carrying': total_buyer_carrying,
            })

            # Update the grand totals
            grand_total_bill += total_bill
            grand_cancel_bill += cancel_bill
            grand_cancel_vat += cancel_vat
            grand_cancel_gross_dis += cancel_gross_dis

        # Calculate payment sums
        if payments.exists():
            collection_mode = payments.first().collection_mode
        else:
            collection_mode = None
        collection_amt = payments.filter(collection_mode="1").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        due_collection_amt = payments.filter(collection_mode="2").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_collection_amt = payments.filter(collection_mode="4").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        refund_amt = payments.filter(collection_mode="3").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_refund_amt = payments.filter(collection_mode="5").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0

        grand_vat_tax = total_vat_tax - grand_cancel_vat
        grand_discount = total_gross_dis - grand_cancel_gross_dis

        grand_net_bill = (grand_total_bill + grand_vat_tax + total_buyer_carrying) - (grand_cancel_bill + grand_discount)
        grand_net_bill = round(grand_net_bill, 0)

        grand_net_coll = (collection_amt + due_collection_amt + adjust_collection_amt) - refund_amt
        net_due_amt = grand_net_bill - grand_net_coll
        net_due_amt = round(net_due_amt, 0)

        # Create a context dictionary with the data
        invoice_items.append({
            'inv_id': invoice.inv_id,
            'inv_no': invoice.inv_no or str(invoice.inv_id),
            'org_id': invoice.org_id.org_id if invoice.org_id else '',
            'org_name': invoice.org_id.org_name if invoice.org_id else '',
            'branch_id': invoice.branch_id.branch_id if invoice.branch_id else '',
            'branch_name': invoice.branch_id.branch_name if invoice.branch_id else '',
            'reg_id': invoice.reg_id.reg_id if invoice.reg_id else '',
            'reg_name': invoice.reg_id.full_name if invoice.reg_id else '',
            'supplier_id': invoice.supplier_id.supplier_id if invoice.supplier_id else '',
            'supplier_name': invoice.supplier_id.supplier_name if invoice.supplier_id else '',
            'invoice_date': invoice.invoice_date,
            'customer_name': invoice.customer_name,
            'gender': invoice.gender,
            'mobile_number': invoice.mobile_number,
            # Add other invoice fields as needed
        })

        payments_amt = [{
            'collection_amt_sum': collection_amt,
            'due_collection_amt_sum': due_collection_amt,
            'adjust_collection_amt': adjust_collection_amt,
            'refund_amt_sum': refund_amt,
            'grand_net_bill': grand_net_bill,
            'grand_net_coll': grand_net_coll,
            'net_due_amt': net_due_amt,
            'collection_mode': collection_mode,
            'adjust_refund_amt_sum': adjust_refund_amt,
        }]
        
        
        for d in delivery_qs:
            delivery_dtls.append({
                'chalan_id': d.chalan_id.chalan_id if d.chalan_id else '',
                'chanaldtl_id': d.chanaldtl_id,
                'invdtl_id': d.invdtl_id.invdtl_id if d.invdtl_id else '',
                'item_id': d.item_id.item_id if d.item_id else '',
                'item_no': d.item_id.item_no if d.item_id else '',
                'item_name': d.item_id.item_name if d.item_id else '',
                'item_type': d.item_id.type_id.type_name if d.item_id and d.item_id.type_id else '',
                'deliver_store_id': d.deliver_store.store_id if d.deliver_store else '',
                'deliver_store': delivered_stores_of(d) or (d.deliver_store.store_name if d.deliver_store else ''),
                'deliver_qty': d.deliver_qty,
                'is_cancel_qty': d.is_cancel_qty,
            })

        context = {
            'invoice_items': invoice_items,
            'invoicedtl_data': invoicedtl_items,
            'payments_amt': payments_amt,
            'delivery_dtls': delivery_dtls,
        }

        # Return the data as a JSON response
        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})


def _board_cancel_rows(request, inv_id, invdtl_ids, net_cancel_qtys, cancel_reasons,
                       chanaldtl_ids, delivery_cancel_qtys, invdtl_qty_is_total):
    """Board / sanitary cancel (full + item wise). Stock left at the delivery chalan, so only the
    delivered qty that is cancelled comes back, to the store it was delivered from.

    invdtl_qty_is_total: True = the page sends the row's total cancel qty (item wise page),
    False = it sends the qty still to cancel (full cancel page: qty - already cancelled).
    A chalan row can never get back more than (deliver_qty - already cancelled); the chalan row's
    stock ledger line is synced, so a resubmit / double click / second tab adds nothing twice."""
    with transaction.atomic():
        invoice = invoice_list.objects.select_for_update().filter(inv_id=inv_id).first()
        if invoice is None:
            raise Http404('Invoice not found')

        # 1) invoice detail cancel qty
        for invdtl_id, cancel_qty, reason in zip(invdtl_ids, net_cancel_qtys, cancel_reasons):
            sent = float(cancel_qty or 0)
            if sent <= 0:
                continue
            invdtl = invoicedtl_list.objects.select_for_update().filter(inv_id=invoice, invdtl_id=int(invdtl_id)).first()
            if invdtl is None:
                raise ValueError(f'Invoice item {invdtl_id} not found')
            if invdtl.is_return:
                # item-return rows are not cancelled (the return stays on the bill)
                continue
            sold_qty = float(invdtl.qty or 0)
            old_cancel = float(invdtl.is_cancel_qty or 0)
            new_total = sent if invdtl_qty_is_total else old_cancel + sent
            new_total = max(0.0, min(new_total, sold_qty))
            if new_total <= old_cancel + 1e-9:
                continue
            invdtl.is_cancel_qty = new_total
            invdtl.cancel_reason = reason
            invdtl.ss_modifier = request.user
            invdtl.save()

        # 2) delivered qty cancel + stock back
        for ch_id, cancel_qty in zip(chanaldtl_ids, delivery_cancel_qtys):
            want = float(cancel_qty or 0)
            if want <= 0:
                continue
            delivery = delivery_Chalandtl_list.objects.select_for_update().filter(
                chanaldtl_id=int(ch_id), inv_id=invoice).first()
            if delivery is None:
                raise ValueError(f'Delivery row {ch_id} not found')
            deliver_qty = float(delivery.deliver_qty or 0)
            old_cancel = float(delivery.is_cancel_qty or 0)
            c = min(want, deliver_qty - old_cancel)
            if c <= 1e-9:
                continue  # already cancelled (resubmit / second tab)

            delivery.is_cancel_qty = old_cancel + c
            delivery.is_update = True
            delivery.ss_modifier = request.user
            delivery.save()

            # pasting delivery: the same share of its components goes back (the pasting item never left stock)
            if restore_on_cancel(delivery, c, request.user):
                continue

            sync_line(delivery.item_id, delivery.deliver_store, -(deliver_qty - delivery.is_cancel_qty),
                      source_type='CHALAN', source_id=delivery.chalan_id_id, source_line=delivery.chanaldtl_id,
                      action='CANCEL', legacy_qty=-(deliver_qty - old_cancel), user=request.user)


def _grocery_cancel_rows(request, inv_id, invdtl_ids, net_cancel_qtys, cancel_reasons, reg_id, org_id, branch_id, collection_mode):
    """Grocery / pharmacy cancel (full + item wise). Stock left at bill save, so a cancel brings it back.

    The page sends, for every row, the row's TOTAL cancelled qty (old cancel + this cancel). Only the
    difference with what is already saved is new; the stock ledger line of the bill row is synced to
    -(qty - total cancel), so a resubmit / double click / second tab never adds stock twice.
    Everything runs in one transaction with the invoice row locked."""
    reg_id = reg_id if reg_id and str(reg_id).isnumeric() else None
    reg_id_instance = get_object_or_404(in_registrations, pk=reg_id) if reg_id else None
    org_id_instance = get_object_or_404(organizationlst, pk=org_id)
    branch_id_instance = get_object_or_404(branchslist, pk=branch_id)

    with transaction.atomic():
        inv_id_instance = invoice_list.objects.select_for_update().filter(pk=inv_id).first()
        if inv_id_instance is None:
            raise Http404('Invoice not found')

        total_can_rate = 0
        for invdtl_id, cancel_qty, inv_cancel_reason in zip(invdtl_ids, net_cancel_qtys, cancel_reasons):
            invoicedtl_instance = invoicedtl_list.objects.select_for_update().filter(
                inv_id=inv_id_instance, invdtl_id=int(invdtl_id)).first()
            if invoicedtl_instance is None:
                raise ValueError(f'Invoice item {invdtl_id} not found')
            if invoicedtl_instance.is_return:
                # item-return rows are not cancelled (the return stays on the bill)
                continue

            sold_qty = float(invoicedtl_instance.qty or 0)
            old_cancel = float(invoicedtl_instance.is_cancel_qty or 0)
            new_total = float(cancel_qty) if cancel_qty not in (None, '') else old_cancel
            new_total = max(0.0, min(new_total, sold_qty))
            if new_total <= old_cancel + 1e-9:
                continue  # nothing new on this row (already cancelled / untouched row)

            invoicedtl_instance.is_cancel_qty = new_total
            invoicedtl_instance.cancel_reason = inv_cancel_reason
            invoicedtl_instance.ss_modifier = request.user
            invoicedtl_instance.save()

            total_can_rate += float(invoicedtl_instance.sales_rate or 0) * (new_total - old_cancel)

            # stock: this bill row must now have moved -(qty - total cancel); the old code had moved -(qty - old cancel)
            sync_line(invoicedtl_instance.item_id, invoicedtl_instance.store_id, -(sold_qty - new_total),
                      source_type='POS_SALE', source_id=inv_id_instance.inv_id,
                      source_line=invoicedtl_instance.invdtl_id, action='CANCEL',
                      legacy_qty=-(sold_qty - old_cancel), user=request.user, org=org_id_instance)

        # Reward calculation based on collection_mode
        if collection_mode == "4":
            total_reward = total_can_rate / 2  # Refund 50% of the canceled amount
        else:
            total_reward = math.floor(total_can_rate / 100)  # 1 point for every 100 units

        if reg_id_instance and total_can_rate > 0:
            reward_obj, created = reward_points.objects.get_or_create(
                reg_id=reg_id_instance,
                org_id=org_id_instance,
                branch_id=branch_id_instance,
                defaults={'reward_balance': total_reward},
            )
            if not created:
                if collection_mode == "4":
                    reward_obj.reward_balance += total_reward
                else:
                    reward_obj.reward_balance -= total_reward  # Deduct reward
                reward_obj.save()

        # Handle refund adjustment for collection_mode "4"
        if collection_mode == "4" and reg_id_instance and total_can_rate > 0:
            payment_list.objects.create(
                inv_id=inv_id_instance,
                pay_mode='1',
                collection_mode='5',  # refund adjustment
                pay_amt=total_can_rate,
                ss_creator=request.user,
                ss_modifier=request.user,
            )


@login_required()
def invoiceCancelAPI(request):
    resp = {'success': False, 'errmsg': 'Update Invoice details Failed'}

    try:
        data = request.POST
        inv_id = resolve_invoice_pk(data.get('can_searchID'))  # inv_no from the search box

        if not inv_id:
            resp['errmsg'] = 'Invalid Invoice ID'
            return JsonResponse(resp)

        _grocery_cancel_rows(
            request, inv_id,
            data.getlist("invoicedtl_id[]"), data.getlist('net_cancelQty[]'), data.getlist('cancel_reason[]'),
            data.get('reg_id_can'), data.get('org_id_can'), data.get('branch_id_can'), data.get('collection_mode'),
        )
        resp = {'success': True, 'msg': 'Successfully updated invoice details!'}

    except Exception as e:
        resp['errmsg'] = f"Error: {str(e)}"

    return JsonResponse(resp)


@login_required()
def boardInvoiceCancelAPI(request):
    resp = {'success': False, 'errmsg': 'Update Failed'}

    try:
        data = request.POST
        inv_id = resolve_invoice_pk(data.get('can_searchID'))  # inv_no from the search box
        if not inv_id:
            return JsonResponse({'success': False, 'errmsg': 'Invalid Invoice ID'})

        _board_cancel_rows(
            request, inv_id,
            data.getlist('invoicedtl_id[]'), data.getlist('net_cancelQty[]'), data.getlist('cancel_reason[]'),
            data.getlist('is_chanaldtl_id[]'), data.getlist('delivery_cancel_qty[]'),
            invdtl_qty_is_total=False,
        )
        resp = {'success': True, 'msg': 'Invoice & Delivery Cancel Successfully Done'}

    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)

# ============================================= invoice cancel end =============================================

# item wise invoice cancel view
@login_required()
def getInvoiceDataAPI(request, inv_id):
    
    try:
        # the search box sends inv_no (old inv_id still accepted)
        inv_id = resolve_invoice_pk(inv_id) or 0
        user = request.user
        
        # Retrieve the invoice based on inv_id or return a 404 error if not found
        invoice = get_object_or_404(invoice_list, inv_id=inv_id)
        
        # --- Organization/Branch access check ---
        invoice_org_id = invoice.org_id.org_id if invoice.org_id else None
        invoice_branch_id = invoice.branch_id.branch_id if invoice.branch_id else None

        if user.org_id != invoice_org_id or user.branch_id != invoice_branch_id:
            resp = {
                'success': False,
                'msg': 'এই ইনভয়েসটি আপনার প্রতিষ্ঠান বা শাখার আওতাধীন নয়। তাই আপনি এটি অ্যাক্সেস করতে পারবেন না।'
            }
            return JsonResponse(resp)

        # Retrieve the related invoicedtl data based on inv_id
        invoicedtl_data = invoicedtl_list.objects.filter(inv_id=inv_id)

        # Retrieve payments related to the invoice
        payments = payment_list.objects.filter(inv_id=invoice)
        # carrying cost buyer wise
        carrying_cost = rent_others_exps.objects.filter(inv_id=invoice)
        
        delivery_qs = delivery_Chalandtl_list.objects.filter(
            inv_id=invoice
        ).select_related(
            'chalan_id',
            'invdtl_id',
            'item_id',
            'deliver_store',
            'item_id__type_id'
        )

        # Initialize lists to store invoicedtl data, invoice data, and payments amounts
        invoicedtl_items = []
        invoice_items = []
        payments_amt = {}
        delivery_dtls = []
        

        grand_total_bill = 0
        grand_cancel_bill = 0
        grand_cancel_vat = 0
        grand_cancel_gross_dis = 0
        total_vat_tax = 0
        total_gross_dis = 0
        total_seller_carrying = 0
        total_buyer_carrying = 0
        adjust_refund_amt = 0
        
        for carrying in carrying_cost:
            if carrying.is_seller==True:
                total_seller_carrying += carrying.other_exps_amt
            if carrying.is_buyer==True:
                total_buyer_carrying += carrying.other_exps_amt

        # Create a list of dictionaries containing invoicedtl data
        for item in invoicedtl_data:
            cancel_item_w_dis = (item.item_w_dis / item.qty) * item.is_cancel_qty

            total_bill = (item.sales_rate * item.qty) - item.item_w_dis
            cancel_bill = (item.sales_rate * item.is_cancel_qty) - cancel_item_w_dis
            cancel_vat = (item.gross_vat_tax / item.qty) * item.is_cancel_qty
            cancel_gross_dis = (item.gross_dis / item.qty) * item.is_cancel_qty

            total_vat_tax += item.gross_vat_tax
            total_gross_dis += item.gross_dis

            invoicedtl_items.append({
                'invdtl_id': item.invdtl_id,
                'item_no': item.item_id.item_no,
                'item_name': item.item_id.item_name + (' (Return)' if item.is_return else ''),
                'is_return': item.is_return,
                'item_type': item.item_id.type_id.type_name,
                # 'batch': item.stock_id.item_batch,
                'item_w_dis': item.item_w_dis,
                'gross_dis': item.gross_dis,
                'vat_tax': item.gross_vat_tax,
                'sales_rate': item.sales_rate,
                'qty': item.qty,
                'canncelled_qty': item.is_cancel_qty,
                'cancel_reason': item.cancel_reason,
                'total_bill': total_bill,
                'total_dis': item.gross_dis,
                'cancel_bill': cancel_bill,
                'cancel_vat': cancel_vat,
                'cancel_gross_dis': cancel_gross_dis,
                'total_seller_carrying': total_seller_carrying,
                'total_buyer_carrying': total_buyer_carrying,
            })

            # Update the grand totals
            grand_total_bill += total_bill
            grand_cancel_bill += cancel_bill
            grand_cancel_vat += cancel_vat
            grand_cancel_gross_dis += cancel_gross_dis

        # Calculate payment sums
        if payments.exists():
            collection_mode = payments.first().collection_mode
        else:
            collection_mode = None
        collection_amt = payments.filter(collection_mode="1").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        due_collection_amt = payments.filter(collection_mode="2").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_collection_amt = payments.filter(collection_mode="4").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        refund_amt = payments.filter(collection_mode="3").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_refund_amt = payments.filter(collection_mode="5").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        
        grand_vat_tax = total_vat_tax - grand_cancel_vat
        grand_discount = total_gross_dis - grand_cancel_gross_dis

        grand_net_bill = (grand_total_bill + grand_vat_tax + total_buyer_carrying) - (grand_cancel_bill + grand_discount)
        grand_net_bill = round(grand_net_bill, 0)

        grand_net_coll = (collection_amt + due_collection_amt + adjust_collection_amt) - refund_amt
        net_due_amt = grand_net_bill - grand_net_coll
        net_due_amt = round(net_due_amt, 0)

        # Create a context dictionary with the data
        invoice_items.append({
            'inv_id': invoice.inv_id,
            'inv_no': invoice.inv_no or str(invoice.inv_id),
            'org_id': invoice.org_id.org_id if invoice.org_id else '',
            'org_name': invoice.org_id.org_name if invoice.org_id else '',
            'branch_id': invoice.branch_id.branch_id if invoice.branch_id else '',
            'branch_name': invoice.branch_id.branch_name if invoice.branch_id else '',
            'reg_id': invoice.reg_id.reg_id if invoice.reg_id else '',
            'reg_name': invoice.reg_id.full_name if invoice.reg_id else '',
            'supplier_id': invoice.supplier_id.supplier_id if invoice.supplier_id else '',
            'supplier_name': invoice.supplier_id.supplier_name if invoice.supplier_id else '',
            'invoice_date': invoice.invoice_date,
            'customer_name': invoice.customer_name,
            'gender': invoice.gender,
            'mobile_number': invoice.mobile_number,
            # Add other invoice fields as needed
        })

        payments_amt = [{
            'collection_amt_sum': collection_amt,
            'due_collection_amt_sum': due_collection_amt,
            'adjust_collection_amt': adjust_collection_amt,
            'refund_amt_sum': refund_amt,
            'grand_net_bill': grand_net_bill,
            'grand_net_coll': grand_net_coll,
            'net_due_amt': net_due_amt,
            'collection_mode': collection_mode,
            'adjust_refund_amt_sum': adjust_refund_amt,
        }]
        
        for d in delivery_qs:
            delivery_dtls.append({
                'chalan_id': d.chalan_id.chalan_id if d.chalan_id else '',
                'chanaldtl_id': d.chanaldtl_id,
                'invdtl_id': d.invdtl_id.invdtl_id if d.invdtl_id else '',
                'item_id': d.item_id.item_id if d.item_id else '',
                'item_no': d.item_id.item_no if d.item_id else '',
                'item_name': d.item_id.item_name if d.item_id else '',
                'item_type': d.item_id.type_id.type_name if d.item_id and d.item_id.type_id else '',
                'deliver_store_id': d.deliver_store.store_id if d.deliver_store else '',
                'deliver_store': delivered_stores_of(d) or (d.deliver_store.store_name if d.deliver_store else ''),
                'deliver_qty': d.deliver_qty,
                'is_cancel_qty': d.is_cancel_qty,
            })

        context = {
            'invoice_items': invoice_items,
            'invoicedtl_data': invoicedtl_items,
            'payments_amt': payments_amt,
            'delivery_dtls': delivery_dtls,
        }

        # Return the data as a JSON response
        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})
    

# item wise invoice cancel update API 
@login_required()
def updateInvoiceCancelAPI(request):
    resp = {'success': False, 'errmsg': 'Update Invoice details Failed'}

    try:
        data = request.POST
        inv_id = resolve_invoice_pk(data.get('searchID'))  # inv_no from the search box

        if not inv_id:
            resp['errmsg'] = 'Invalid Invoice ID'
            return JsonResponse(resp)

        _grocery_cancel_rows(
            request, inv_id,
            data.getlist("invoicedtl_id[]"), data.getlist('net_cancelQty[]'), data.getlist('cancel_reason[]'),
            data.get('reg_id_itmcan'), data.get('org_id_itmcan'), data.get('branch_id_itmcan'), data.get('collection_mode-itmcan'),
        )
        resp = {'success': True, 'msg': 'Successfully updated invoice details!'}

    except Exception as e:
        resp['errmsg'] = f"Error: {str(e)}"

    return JsonResponse(resp)


@login_required()
def boardSaveItemWiseInvoiceCancelAPI(request):
    resp = {'success': False, 'errmsg': 'Update Invoice details Failed'}

    try:
        data = request.POST
        inv_id = resolve_invoice_pk(data.get('searchID'))  # inv_no from the search box
        if not inv_id:
            resp['errmsg'] = 'Invalid Invoice ID'
            return JsonResponse(resp)

        _board_cancel_rows(
            request, inv_id,
            data.getlist("invoicedtl_id[]"), data.getlist('net_cancelQty[]'), data.getlist('cancel_reason[]'),
            data.getlist('is_ItemWchanaldtl_id[]'), data.getlist('itemWdelivery_can_qty[]'),
            invdtl_qty_is_total=True,
        )
        resp = {'success': True, 'msg': 'Successfully updated invoice details!'}

    except Exception as e:
        resp['errmsg'] = f"Error: {str(e)}"

    return JsonResponse(resp)


@login_required()
def getDueRefundDataAPI(request, inv_id):
    
    try:
        # the search box sends inv_no (old inv_id still accepted)
        inv_id = resolve_invoice_pk(inv_id) or 0
        user = request.user
        # Retrieve the invoice based on inv_id or return a 404 error if not found
        invoice = get_object_or_404(invoice_list, inv_id=inv_id)
        
        # --- Organization/Branch access check ---
        invoice_org_id = invoice.org_id.org_id if invoice.org_id else None
        invoice_branch_id = invoice.branch_id.branch_id if invoice.branch_id else None

        if user.org_id != invoice_org_id or user.branch_id != invoice_branch_id:
            resp = {
                'success': False,
                'msg': 'এই ইনভয়েসটি আপনার প্রতিষ্ঠান বা শাখার আওতাধীন নয়। তাই আপনি এটি অ্যাক্সেস করতে পারবেন না।'
            }
            return JsonResponse(resp)

        # Retrieve the related invoicedtl data based on inv_id
        invoicedtl_data = invoicedtl_list.objects.filter(inv_id=inv_id)
        invoicedtl_count = invoicedtl_list.objects.filter(inv_id=inv_id).count()

        # Retrieve payments related to the invoice
        payments = payment_list.objects.filter(inv_id=invoice)
        # carrying cost buyer wise
        carrying_cost = rent_others_exps.objects.filter(inv_id=invoice)

        # Initialize lists to store invoicedtl data, invoice data, and payments amounts
        invoicedtl_items = []
        invoice_items = []
        payments_amt = {}

        grand_total_bill = 0
        grand_cancel_bill = 0
        grand_cancel_vat = 0
        grand_cancel_gross_dis = 0
        total_vat_tax = 0
        total_gross_dis = 0
        total_seller_carrying = 0
        total_buyer_carrying = 0
        adjust_refund_amt = 0
        
        for carrying in carrying_cost:
            if carrying.is_seller==True:
                total_seller_carrying += carrying.other_exps_amt
            if carrying.is_buyer==True:
                total_buyer_carrying += carrying.other_exps_amt

        # Create a list of dictionaries containing invoicedtl data
        for item in invoicedtl_data:
            cancel_item_w_dis = (item.item_w_dis / item.qty) * item.is_cancel_qty

            total_bill = (item.sales_rate * item.qty) - item.item_w_dis
            cancel_bill = (item.sales_rate * item.is_cancel_qty) - cancel_item_w_dis
            cancel_vat = (item.gross_vat_tax / item.qty) * item.is_cancel_qty
            cancel_gross_dis = (item.gross_dis / item.qty) * item.is_cancel_qty

            total_vat_tax += item.gross_vat_tax
            total_gross_dis += item.gross_dis

            invoicedtl_items.append({
                'invdtl_id': item.invdtl_id,
                'item_no': item.item_id.item_no,
                'item_name': item.item_id.item_name + (' (Return)' if item.is_return else ''),
                'is_return': item.is_return,
                'item_type': item.item_id.type_id.type_name,
                # 'batch': item.stock_id.item_batch,
                'item_w_dis': item.item_w_dis,
                'gross_dis': item.gross_dis,
                'vat_tax': item.gross_vat_tax,
                'sales_rate': item.sales_rate,
                'qty': item.qty,
                'canncelled_qty': item.is_cancel_qty,
                'cancel_reason': item.cancel_reason,
                'total_bill': total_bill,
                'total_dis': item.gross_dis,
                'cancel_bill': cancel_bill,
                'cancel_vat': cancel_vat,
                'cancel_gross_dis': cancel_gross_dis,
                'total_seller_carrying': total_seller_carrying,
                'total_buyer_carrying': total_buyer_carrying,
            })

            # Update the grand totals
            grand_total_bill += total_bill
            grand_cancel_bill += cancel_bill
            grand_cancel_vat += cancel_vat
            grand_cancel_gross_dis += cancel_gross_dis

        # Calculate payment sums
        if payments.exists():
            collection_mode = payments.first().collection_mode
        else:
            collection_mode = None
        collection_amt = payments.filter(collection_mode="1").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        due_collection_amt = payments.filter(collection_mode="2").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_collection_amt = payments.filter(collection_mode="4").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        refund_amt = payments.filter(collection_mode="3").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_refund_amt = payments.filter(collection_mode="5").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0

        grand_vat_tax = total_vat_tax - grand_cancel_vat
        grand_discount = total_gross_dis - grand_cancel_gross_dis

        grand_net_bill = (grand_total_bill + grand_vat_tax + total_buyer_carrying) - (grand_cancel_bill + grand_discount)
        grand_net_bill = round(grand_net_bill, 0)

        grand_net_coll = (collection_amt + due_collection_amt + adjust_collection_amt) - refund_amt
        net_due_amt = grand_net_bill - grand_net_coll
        net_due_amt = round(net_due_amt, 0)

        # Create a context dictionary with the data
        invoice_items.append({
            'inv_id': invoice.inv_id,
            'inv_no': invoice.inv_no or str(invoice.inv_id),
            'org_id': invoice.org_id.org_id if invoice.org_id else '',
            'org_name': invoice.org_id.org_name if invoice.org_id else '',
            'branch_id': invoice.branch_id.branch_id if invoice.branch_id else '',
            'branch_name': invoice.branch_id.branch_name if invoice.branch_id else '',
            'reg_id': invoice.reg_id.reg_id if invoice.reg_id else '',
            'reg_name': invoice.reg_id.full_name if invoice.reg_id else '',
            'supplier_id': invoice.supplier_id.supplier_id if invoice.supplier_id else '',
            'supplier_name': invoice.supplier_id.supplier_name if invoice.supplier_id else '',
            'invoice_date': invoice.invoice_date,
            'customer_name': invoice.customer_name,
            'gender': invoice.gender,
            'mobile_number': invoice.mobile_number,
            # Add other invoice fields as needed
        })

        payments_amt = [{
            'collection_amt_sum': collection_amt,
            'due_collection_amt_sum': due_collection_amt,
            'adjust_collection_amt': adjust_collection_amt,
            'refund_amt_sum': refund_amt,
            'grand_net_bill': grand_net_bill,
            'grand_net_coll': grand_net_coll,
            'net_due_amt': net_due_amt,
            'collection_mode': collection_mode,
            'adjust_refund_amt_sum': adjust_refund_amt,
        }]

        context = {
            'invoice_items': invoice_items,
            'invoicedtl_data': invoicedtl_items,
            'payments_amt': payments_amt,
        }

        # Return the data as a JSON response
        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})
    

# refund collection data view
@login_required()
def getRefundAmountDataAPI(request, inv_id):
    
    try:
        # the search box sends inv_no (old inv_id still accepted)
        inv_id = resolve_invoice_pk(inv_id) or 0
        user = request.user
        
        # Retrieve the invoice based on inv_id or return a 404 error if not found
        invoice = get_object_or_404(invoice_list, inv_id=inv_id)
        
        # --- Organization/Branch access check ---
        invoice_org_id = invoice.org_id.org_id if invoice.org_id else None
        invoice_branch_id = invoice.branch_id.branch_id if invoice.branch_id else None

        if user.org_id != invoice_org_id or user.branch_id != invoice_branch_id:
            resp = {
                'success': False,
                'msg': 'এই ইনভয়েসটি আপনার প্রতিষ্ঠান বা শাখার আওতাধীন নয়। তাই আপনি এটি অ্যাক্সেস করতে পারবেন না।'
            }
            return JsonResponse(resp)

        # Retrieve the related invoicedtl data based on inv_id
        invoicedtl_data = invoicedtl_list.objects.filter(inv_id=inv_id)

        # Retrieve payments related to the invoice
        payments = payment_list.objects.filter(inv_id=invoice)
        # carrying cost buyer wise
        carrying_cost = rent_others_exps.objects.filter(inv_id=invoice)

        # Initialize lists to store invoicedtl data, invoice data, and payments amounts
        invoicedtl_items = []
        invoice_items = []
        payments_amt = {}

        grand_total_bill = 0
        grand_cancel_bill = 0
        grand_cancel_vat = 0
        grand_cancel_gross_dis = 0
        total_vat_tax = 0
        total_gross_dis = 0
        total_seller_carrying = 0
        total_buyer_carrying = 0
        adjust_refund_amt = 0
        
        for carrying in carrying_cost:
            if carrying.is_seller==True:
                total_seller_carrying += carrying.other_exps_amt
            if carrying.is_buyer==True:
                total_buyer_carrying += carrying.other_exps_amt

        # Create a list of dictionaries containing invoicedtl data
        for item in invoicedtl_data:
            cancel_item_w_dis = (item.item_w_dis / item.qty) * item.is_cancel_qty

            total_bill = (item.sales_rate * item.qty) - item.item_w_dis
            cancel_bill = (item.sales_rate * item.is_cancel_qty) - cancel_item_w_dis
            cancel_vat = (item.gross_vat_tax / item.qty) * item.is_cancel_qty
            cancel_gross_dis = (item.gross_dis / item.qty) * item.is_cancel_qty

            total_vat_tax += item.gross_vat_tax
            total_gross_dis += item.gross_dis

            invoicedtl_items.append({
                'invdtl_id': item.invdtl_id,
                'item_no': item.item_id.item_no,
                'item_name': item.item_id.item_name + (' (Return)' if item.is_return else ''),
                'is_return': item.is_return,
                'item_type': item.item_id.type_id.type_name,
                # 'batch': item.stock_id.item_batch,
                'item_w_dis': item.item_w_dis,
                'gross_dis': item.gross_dis,
                'vat_tax': item.gross_vat_tax,
                'sales_rate': item.sales_rate,
                'qty': item.qty,
                'canncelled_qty': item.is_cancel_qty,
                'cancel_reason': item.cancel_reason,
                'total_bill': total_bill,
                'total_dis': item.gross_dis,
                'cancel_bill': cancel_bill,
                'cancel_vat': cancel_vat,
                'cancel_gross_dis': cancel_gross_dis,
                'total_seller_carrying': total_seller_carrying,
                'total_buyer_carrying': total_buyer_carrying,
            })

            # Update the grand totals
            grand_total_bill += total_bill
            grand_cancel_bill += cancel_bill
            grand_cancel_vat += cancel_vat
            grand_cancel_gross_dis += cancel_gross_dis

        # Calculate payment sums
        if payments.exists():
            collection_mode = payments.first().collection_mode
        else:
            collection_mode = None
        collection_amt = payments.filter(collection_mode="1").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        due_collection_amt = payments.filter(collection_mode="2").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_collection_amt = payments.filter(collection_mode="4").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        refund_amt = payments.filter(collection_mode="3").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0
        adjust_refund_amt = payments.filter(collection_mode="5").aggregate(pay_amt_sum=Sum('pay_amt'))['pay_amt_sum'] or 0

        grand_vat_tax = total_vat_tax - grand_cancel_vat
        grand_discount = total_gross_dis - grand_cancel_gross_dis

        grand_net_bill = (grand_total_bill + grand_vat_tax + total_buyer_carrying) - (grand_cancel_bill + grand_discount)
        grand_net_bill = round(grand_net_bill, 0)

        grand_net_coll = (collection_amt + due_collection_amt + adjust_collection_amt) - refund_amt
        net_due_amt = grand_net_bill - grand_net_coll
        net_due_amt = round(net_due_amt, 0)

        # + tot_carrying

        # Create a context dictionary with the data
        invoice_items.append({
            'inv_id': invoice.inv_id,
            'inv_no': invoice.inv_no or str(invoice.inv_id),
            'org_id': invoice.org_id.org_id if invoice.org_id else '',
            'org_name': invoice.org_id.org_name if invoice.org_id else '',
            'branch_id': invoice.branch_id.branch_id if invoice.branch_id else '',
            'branch_name': invoice.branch_id.branch_name if invoice.branch_id else '',
            'reg_id': invoice.reg_id.reg_id if invoice.reg_id else '',
            'reg_name': invoice.reg_id.full_name if invoice.reg_id else '',
            'supplier_id': invoice.supplier_id.supplier_id if invoice.supplier_id else '',
            'supplier_name': invoice.supplier_id.supplier_name if invoice.supplier_id else '',
            'invoice_date': invoice.invoice_date,
            'customer_name': invoice.customer_name,
            'gender': invoice.gender,
            'mobile_number': invoice.mobile_number,
            # Add other invoice fields as needed
        })

        payments_amt = [{
            'collection_amt_sum': collection_amt,
            'due_collection_amt_sum': due_collection_amt,
            'adjust_collection_amt': adjust_collection_amt,
            'refund_amt_sum': refund_amt,
            'grand_net_bill': grand_net_bill,
            'grand_net_coll': grand_net_coll,
            'net_due_amt': net_due_amt,
            'collection_mode': collection_mode,
            'adjust_refund_amt_sum': adjust_refund_amt,
        }]

        # buyer's carrying cost: charged on the bill, already refunded, still refundable (Refund tab box,
        # "Carrying Cost Buyer ferot" in refund_collection.html)
        from item_pos.pos_return import buyer_carrying_info
        cc_charged, cc_back, cc_available = buyer_carrying_info(invoice)
        payments_amt[0].update({'carrying_charged': cc_charged, 'carrying_back': cc_back, 'carrying_available': cc_available})

        context = {
            'invoice_items': invoice_items,
            'invoicedtl_data': invoicedtl_items,
            'payments_amt': payments_amt,
        }

        # Return the data as a JSON response
        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})


    
def _extra_pay_legs(data, prefix=''):
    """Extra pay mode lines of the multi pay mode box (static/due_refund_style/js/multi_paymode.js).
    Returns a list of dicts, only lines with an amount above 0. Raises ValueError on bad input."""
    modes = data.getlist(prefix + 'extra_pay_mode[]')
    amts = data.getlist(prefix + 'extra_pay_amt[]')
    cards = data.getlist(prefix + 'extra_card_info[]')
    mobs = data.getlist(prefix + 'extra_pay_mob_number[]')
    refs = data.getlist(prefix + 'extra_pay_reference[]')
    banks = data.getlist(prefix + 'extra_bank_name[]')
    accts = data.getlist(prefix + 'extra_pay_account[]')   # account (Banks Setup) of each line, '' when none

    def at(lst, i):
        return (lst[i] if i < len(lst) else '') or ''

    legs = []
    for i, mode in enumerate(modes):
        mode = str(mode or '').strip()
        amt_txt = at(amts, i).strip()
        if not amt_txt:
            continue
        amt = round(float(amt_txt), 2)
        if amt < 0:
            raise ValueError('Pay amount can not be minus.')
        if amt == 0:
            continue
        if mode not in ('1', '2', '3', '4', '5', '6', '7', '8', '9'):
            raise ValueError('Please select a valid pay mode.')
        legs.append({
            'pay_mode': mode,
            'pay_amt': amt,
            'card_info': at(cards, i)[:50],
            'pay_mob_number': at(mobs, i)[:50],
            'pay_reference': at(refs, i)[:50],
            'bank_name': at(banks, i)[:50],
            'pay_account': at(accts, i).strip() if len(accts) == len(modes) else '',
        })
    return legs


# save due refund collection
@login_required()
def saveDueCollectionAmountAPI(request):
    resp = {'status': 'failed', 'msg': 'Failed'}
    data = request.POST

    inv_id = resolve_invoice_pk(data.get('dueRef_searchID'))  # inv_no from the search box
    org_id = data.get('org_id_due')
    branch_id = data.get('branch_id_due')
    due_amt = float(data.get('total_due_amount'))
    payment_amt = float(data.get('total_payment_amt'))
    collection_mode = int(data.get('pay_Collection_mode'))
    pay_mode = int(data.get('pay_mode'))
    # Extracting and parsing invdtl_id and gross_dis arrays
    try:
        invdtl_ids = list(map(int, data.getlist('invdtl_id[]')))
        gross_disc = list(map(float, data.getlist('gross_dis[]')))
    except ValueError as e:
        resp['errmsg'] = f"Invalid data format: {str(e)}"
        return JsonResponse(resp)

    # multi pay mode: extra lines besides the first pay row
    try:
        extra_legs = _extra_pay_legs(data)
    except ValueError as e:
        return JsonResponse({'success': False, 'errmsg': str(e)})
    total_paid = round(payment_amt + sum(l['pay_amt'] for l in extra_legs), 2)
    if payment_amt < 0:
        return JsonResponse({'success': False, 'errmsg': 'Pay amount can not be minus.'})
    if total_paid <= 0:
        return JsonResponse({'success': False, 'errmsg': 'Please enter the pay amount.'})
    # (bill - return) above what was paid -> due collection, up to the due only (more would turn into a refund)
    if collection_mode == 2 and due_amt > 0 and total_paid > round(due_amt, 2) + 0.001:
        return JsonResponse({'success': False, 'errmsg': 'Total collection (%s Tk) is more than the due (%s Tk).' % (total_paid, round(due_amt, 2))})

    try:
        if due_amt > 0:
            if collection_mode == 3:
                return JsonResponse({'success': False, 'errmsg': 'This Invoice refund not found. Need to Due Collection.'})
        elif due_amt < 0:
            # (bill - return) below what was paid: nothing to collect, the customer gets money back (Refund tab)
            if collection_mode in (2, 4):
                return JsonResponse({'success': False, 'errmsg': 'This Invoice Needs to be refunded. Please Refund This Invoice.'})

        elif due_amt == 0:
            return JsonResponse({'success': False, 'errmsg': 'This Invoice Has No Due ...'})

        with transaction.atomic():

            invoice = invoice_list.objects.get(inv_id=inv_id)

            given_amt = data['given_amt'] if data['given_amt'].strip() else 0
            change_amt = data['change_amt'] if data['change_amt'].strip() else 0

            org_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)

            for invdtl_id, gross_dis in zip(invdtl_ids, gross_disc):
                # Update the gross_dis field for the corresponding invdtl_id
                invoicedtl_list.objects.filter(invdtl_id=invdtl_id).update(gross_dis=gross_dis)

            # Create and save the payment record of the first pay row (skipped when it is 0 and other pay modes are used)
            cash_paid = 0.0
            if payment_amt > 0 or not extra_legs:
                from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
                pay_bank, pay_mb, pay_acc_label = resolve_pay_account(*user_org_branch(request.user, org_instance.org_id, branch_instance.branch_id), data['pay_mode'],
                                                                      data.get('pay_account_id'), required=payment_amt > 0)
                due_ref_payment = payment_list(
                    inv_id=invoice,
                    pay_mode=data['pay_mode'],
                    collection_mode=data['pay_Collection_mode'],
                    pay_amt=payment_amt,
                    given_amt=given_amt,
                    change_amt=change_amt,
                    card_info=data['card_info'],
                    pay_mob_number=data['pay_mob_number'],
                    pay_reference=data['pay_reference'],
                    bank_name=pay_acc_label or data['bank_name'],
                    bank_id=pay_bank,
                    mb_account_id=pay_mb,
                    remarks=data['remarks'],
                    ss_creator=request.user,
                    ss_modifier=request.user,
                )
                due_ref_payment.save()
                if pay_mode == 1:
                    cash_paid += payment_amt

            # multi pay mode: one payment row for every other pay mode line
            for leg in extra_legs:
                from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
                leg_bank, leg_mb, leg_label = resolve_pay_account(*user_org_branch(request.user, org_instance.org_id, branch_instance.branch_id), leg['pay_mode'], leg['pay_account'])
                payment_list(
                    inv_id=invoice,
                    pay_mode=leg['pay_mode'],
                    collection_mode=data['pay_Collection_mode'],
                    pay_amt=leg['pay_amt'],
                    card_info=leg['card_info'],
                    pay_mob_number=leg['pay_mob_number'],
                    pay_reference=leg['pay_reference'],
                    bank_name=leg_label or leg['bank_name'],
                    bank_id=leg_bank,
                    mb_account_id=leg_mb,
                    remarks=data['remarks'],
                    ss_creator=request.user,
                    ss_modifier=request.user,
                ).save()
                if leg['pay_mode'] == '1':
                    cash_paid += leg['pay_amt']

            if due_amt > 0 and collection_mode == 2 and cash_paid > 0:
                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=org_instance,
                    branch_id=branch_instance,
                    defaults={
                        'on_hand_cash': 0,  # Initialize to 0 if a new record is created
                    }
                )
                # Update the on_hand_cash by adding the cash part of the collection
                cashOnHands.on_hand_cash = F('on_hand_cash') + cash_paid
                cashOnHands.save()
                # Refresh from the database to get the updated value of on_hand_cash
                cashOnHands.refresh_from_db()

            resp['status'] = 'success'
            resp['invoice_id'] = invoice.inv_id
            resp['invoice_no'] = invoice.inv_no

            return JsonResponse({'success': True, 'msg': 'Successful!'})
    except Exception as e:
        print("Unexpected error:", sys.exc_info()[0])
        resp['errmsg'] = str(e)
        return JsonResponse(resp)
    


@login_required()
def saveRefundAmountAPI(request):
    resp = {'status': 'failed', 'msg': 'Failed'}
    data = request.POST

    inv_id = resolve_invoice_pk(data.get('refAmt_searchID'))  # inv_no from the search box
    org_id = data.get('org_id')
    branch_id = data.get('branch_id')
    refund_amt = float(data.get('total_due_amount_ref') or 0)
    payment_amt = float(data.get('total_payment_amt_ref') or 0)
    collection_mode = int(data.get('pay_Collection_mode_ref'))
    pay_mode_ref = int(data.get('pay_mode_ref'))
    # bKash/Nagad cash out charge given back to the customer with this refund (optional)
    try:
        cashout_back = max(float(data.get('cashout_back') or 0), 0)
    except (TypeError, ValueError):
        cashout_back = 0
    # buyer's carrying cost given back to the customer with this refund (optional, typed by hand)
    try:
        carrying_back = round(max(float(data.get('carrying_back') or 0), 0), 2)
    except (TypeError, ValueError):
        carrying_back = 0

    # multi pay mode: extra lines besides the first pay row
    try:
        extra_legs = _extra_pay_legs(data, 'ref_')
    except ValueError as e:
        return JsonResponse({'success': False, 'errmsg': str(e)})
    first_row_amt = payment_amt
    if first_row_amt < 0:
        return JsonResponse({'success': False, 'errmsg': 'Pay amount can not be minus.'})
    # every check below works on the total refund of all pay modes
    payment_amt = round(first_row_amt + sum(l['pay_amt'] for l in extra_legs), 2)

    try:
        if carrying_back > 0:
            from item_pos.pos_return import buyer_carrying_info
            if collection_mode != 3:
                return JsonResponse({'success': False, 'errmsg': 'Carrying cost refund only with Collection Mode "Refund".'})
            _c, _b, cc_available = buyer_carrying_info(invoice_list.objects.get(inv_id=inv_id))
            if carrying_back > cc_available + 0.001:
                return JsonResponse({'success': False, 'errmsg': 'Carrying cost refund can not be more than %s Tk.' % cc_available})
        # the carrying cost given back comes off the bill, so the customer is owed that much more
        refund_due = refund_amt - carrying_back
        if carrying_back > 0 and (payment_amt < 0 or payment_amt > max(-refund_due, 0) + 0.001):
            return JsonResponse({'success': False, 'errmsg': 'Refund amount is more than the refundable amount (%s Tk).' % max(-refund_due, 0)})
        if cashout_back > 0:
            from item_pos.pos_return import cashout_charge_info
            if collection_mode != 3:
                return JsonResponse({'success': False, 'errmsg': 'Cash out charge back only with Collection Mode "Refund".'})
            _t, _b, co_available = cashout_charge_info(invoice_list.objects.get(inv_id=inv_id))
            if cashout_back > co_available + 0.001:
                return JsonResponse({'success': False, 'errmsg': 'Cash out charge back can not be more than %s Tk.' % co_available})
            if payment_amt < 0 or payment_amt > max(-refund_due, 0) + 0.001:
                return JsonResponse({'success': False, 'errmsg': 'Refund amount is more than the refundable amount.'})
        if cashout_back > 0 and refund_due >= 0:
            pass  # only the cash out charge is given back (bill has nothing to refund)
        elif refund_due > 0:
            if collection_mode == 3:
                return JsonResponse({'success': False, 'errmsg': 'This Invoice refund not found. Need to Due Collection.'})
        elif refund_due < 0:
            if collection_mode == 2:
                return JsonResponse({'success': False, 'errmsg': 'Please Select Collection Mode "Refund" ...'})
        elif refund_due == 0:
            return JsonResponse({'success': False, 'errmsg': 'This Invoice Has No Due ...'})

        # (bill - return) below what was paid -> refund, up to the refundable amount only
        if collection_mode == 3 and payment_amt > max(-refund_due, 0) + 0.001:
            return JsonResponse({'success': False, 'errmsg': 'Total refund (%s Tk) is more than the refundable amount (%s Tk).' % (payment_amt, round(max(-refund_due, 0), 2))})

        with transaction.atomic():

            invoice = invoice_list.objects.get(inv_id=inv_id)

            given_amt = data['given_amt_ref'] if data['given_amt_ref'].strip() else 0
            change_amt = data['change_amt_ref'] if data['change_amt_ref'].strip() else 0

            org_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)

            # Create and save the payment record
            from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
            pay_bank, pay_mb, pay_acc_label = resolve_pay_account(*user_org_branch(request.user, org_instance.org_id, branch_instance.branch_id), data['pay_mode_ref'],
                                                                  data.get('pay_account_id_ref'), required=first_row_amt > 0)
            due_ref_payment = payment_list(
                inv_id=invoice,
                pay_mode=data['pay_mode_ref'],
                collection_mode=data['pay_Collection_mode_ref'],
                pay_amt=first_row_amt,
                given_amt=given_amt,
                change_amt=change_amt,
                card_info=data['card_info_ref'],
                pay_mob_number=data['pay_mob_number_ref'],
                pay_reference=data['pay_reference_ref'],
                bank_name=pay_acc_label or data['bank_name_ref'],
                bank_id=pay_bank,
                mb_account_id=pay_mb,
                remarks=data['remarks_ref'],
                cashout_charge=cashout_back,
                descriptions=('Carrying cost refund %s Tk' % carrying_back) if carrying_back > 0 else None,
                ss_creator=request.user,
                ss_modifier=request.user,
            )
            due_ref_payment.save()

            # multi pay mode: one payment row for every other pay mode line
            cash_refund = first_row_amt if pay_mode_ref == 1 else 0.0
            for leg in extra_legs:
                from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
                leg_bank, leg_mb, leg_label = resolve_pay_account(*user_org_branch(request.user, org_instance.org_id, branch_instance.branch_id), leg['pay_mode'], leg['pay_account'])
                payment_list(
                    inv_id=invoice,
                    pay_mode=leg['pay_mode'],
                    collection_mode=data['pay_Collection_mode_ref'],
                    pay_amt=leg['pay_amt'],
                    card_info=leg['card_info'],
                    pay_mob_number=leg['pay_mob_number'],
                    pay_reference=leg['pay_reference'],
                    bank_name=leg_label or leg['bank_name'],
                    bank_id=leg_bank,
                    mb_account_id=leg_mb,
                    remarks=data['remarks_ref'],
                    ss_creator=request.user,
                    ss_modifier=request.user,
                ).save()
                if leg['pay_mode'] == '1':
                    cash_refund += leg['pay_amt']

            if carrying_back > 0:
                # minus buyer carrying row: takes the carrying cost off the bill in every report and in the accounts
                from item_pos.pos_return import save_carrying_refund
                save_carrying_refund(invoice, carrying_back, request.user, org_instance, branch_instance, due_ref_payment.cash_point_ref)

            if collection_mode == 3 and (refund_due < 0 or cashout_back > 0):
                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=org_instance,
                    branch_id=branch_instance,
                    defaults={
                        'on_hand_cash': 0,  # Initialize to 0 if a new record is created
                    }
                )

                cash_out = cash_refund + (cashout_back if pay_mode_ref == 1 else 0)
                if cash_out:
                    # Update the on_hand_cash by subs the cash part of the refund (+ cash out charge given back)
                    cashOnHands.on_hand_cash = F('on_hand_cash') - cash_out
                    cashOnHands.save()
                    # Refresh from the database to get the updated value of on_hand_cash
                    cashOnHands.refresh_from_db()

            resp['status'] = 'success'
            resp['invoice_id'] = invoice.inv_id
            resp['invoice_no'] = invoice.inv_no

            return JsonResponse({'success': True, 'msg': 'Successful!'})
    except Exception as e:
        print("Unexpected error:", sys.exc_info()[0])
        resp['errmsg'] = str(e)
        return JsonResponse(resp)