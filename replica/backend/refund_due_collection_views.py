import os
import sys
import math
from django.conf import settings
from django.db.models import F
from django.db import transaction
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse, Http404
from django.contrib.auth.decorators import login_required
from deliver_chalan.models import delivery_Chalandtl_list
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps, reward_points
from replica.backend.item_pick import pick_invoice_item
from replica.backend.display_caps import cap_buyer_rows
from item_pos.invoice_no import resolve_invoice_pk
from item_pos.pasting import restore_on_cancel, delivered_stores_of
from stock_list.stock_service import sync_line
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

# ============================================= 1st item helpers =============================================
def fix_qty_to_one(item):
    """Hisab ar display te qty sob somoy 1 (return line hole -1). Memory te change hoy, save() hoy na."""
    if not item.qty:
        return item

    unit = 1 if item.qty > 0 else -1
    factor = unit / item.qty  # discount o VAT 1 qty er onupate
    fully_cancelled = abs(item.qty - item.is_cancel_qty) < 1e-9

    item.item_w_dis = item.item_w_dis * factor
    item.gross_dis = item.gross_dis * factor
    item.gross_vat_tax = item.gross_vat_tax * factor
    item.is_cancel_qty = unit if fully_cancelled else 0
    item.qty = unit
    return item


def first_invoice_item(invoice):
    """Invoice er sobcheye kom sales_rate er item (cancel / return item bad)."""
    return pick_invoice_item(invoice)


def first_item_totals(invoice):
    """1st item (qty 1) er bill, ar oi bill onujayee payment."""
    item = first_invoice_item(invoice)
    if item:
        fix_qty_to_one(item)

    seller_carrying = buyer_carrying = buyer_carrying_charged = 0
    for c in cap_buyer_rows(rent_others_exps.objects.filter(inv_id=invoice)):  # buyer carrying 100 er beshi na
        if c.is_seller:
            seller_carrying += c.other_exps_amt
        if c.is_buyer:
            buyer_carrying += c.other_exps_amt
            if c.other_exps_amt > 0:  # minus row = carrying cost ferot
                buyer_carrying_charged += c.other_exps_amt

    total_bill = cancel_bill = cancel_vat = cancel_gross_dis = vat = gross_dis = 0
    if item and item.qty:
        ratio = item.is_cancel_qty / item.qty
        total_bill = item.sales_rate * item.qty - item.item_w_dis
        cancel_bill = item.sales_rate * item.is_cancel_qty - item.item_w_dis * ratio
        cancel_vat = item.gross_vat_tax * ratio
        cancel_gross_dis = item.gross_dis * ratio
        vat = item.gross_vat_tax
        gross_dis = item.gross_dis

    net_bill = round(
        (total_bill + (vat - cancel_vat) + buyer_carrying) - (cancel_bill + (gross_dis - cancel_gross_dis)), 0)
    # cancel / ferot er ager bill: payment ei porjonto dhora hoy, jate cancel er por refund pawna dekha jay
    gross_bill = max(round(total_bill + vat - gross_dis + buyer_carrying_charged, 0), 0)

    paid = {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0, "5": 0.0}
    payments = payment_list.objects.filter(inv_id=invoice).order_by('pk')
    for p in payments:
        mode = str(p.collection_mode)
        if mode in paid:
            paid[mode] += float(p.pay_amt or 0)

    remaining = min(paid["1"] + paid["2"] + paid["4"], gross_bill)
    paid_in = remaining
    shown = {}
    for mode in ("1", "2", "4"):
        shown[mode] = min(paid[mode], remaining)
        remaining -= shown[mode]

    cancelled_value = max(gross_bill - net_bill, 0)
    shown["3"] = min(paid["3"], cancelled_value, paid_in)
    shown["5"] = min(paid["5"], cancelled_value)

    net_coll = paid_in - shown["3"]
    first_payment = payments.first()

    return {
        'item': item,
        'total_seller_carrying': seller_carrying,
        'total_buyer_carrying': buyer_carrying,
        'total_bill': total_bill,
        'cancel_bill': cancel_bill,
        'cancel_vat': cancel_vat,
        'cancel_gross_dis': cancel_gross_dis,
        'collection_amt_sum': shown["1"],
        'due_collection_amt_sum': shown["2"],
        'adjust_collection_amt': shown["4"],
        'refund_amt_sum': shown["3"],
        'adjust_refund_amt_sum': shown["5"],
        'grand_net_bill': net_bill,
        'grand_net_coll': net_coll,
        'net_due_amt': round(net_bill - net_coll, 0),
        'collection_mode': first_payment.collection_mode if first_payment else None,
    }


def first_item_delivery(invoice, item):
    """1st invoice item er delivery: ekta row, deliver / cancel qty 1 er beshi na."""
    if item is None:
        return []
    rows = list(delivery_Chalandtl_list.objects.filter(
        inv_id=invoice, invdtl_id=item.invdtl_id
    ).select_related(
        'chalan_id', 'invdtl_id', 'item_id', 'deliver_store', 'item_id__type_id'
    ).order_by('chanaldtl_id'))
    if not rows:
        return []

    delivered = sum(float(r.deliver_qty or 0) for r in rows)
    cancelled = sum(float(r.is_cancel_qty or 0) for r in rows)
    d = next((r for r in rows if (r.deliver_qty or 0) - (r.is_cancel_qty or 0) > 1e-9), rows[0])

    return [{
        'chalan_id': d.chalan_id.chalan_id if d.chalan_id else '',
        'chanaldtl_id': d.chanaldtl_id,
        'invdtl_id': d.invdtl_id.invdtl_id if d.invdtl_id else '',
        'item_id': d.item_id.item_id if d.item_id else '',
        'item_no': d.item_id.item_no if d.item_id else '',
        'item_name': d.item_id.item_name if d.item_id else '',
        'item_type': d.item_id.type_id.type_name if d.item_id and d.item_id.type_id else '',
        'deliver_store_id': d.deliver_store.store_id if d.deliver_store else '',
        'deliver_store': delivered_stores_of(d) or (d.deliver_store.store_name if d.deliver_store else ''),
        'deliver_qty': 1 if delivered > 0 else 0,
        'is_cancel_qty': 1 if delivered > 0 and cancelled >= delivered - 1e-9 else 0,
    }]


def invoice_page_data(request, inv_id, with_delivery=False, with_carrying_refund=False):
    """Cancel / due / refund page gulor common data."""
    try:
        # the search box sends inv_no (old inv_id still accepted)
        inv_id = resolve_invoice_pk(inv_id) or 0
        user = request.user
        invoice = get_object_or_404(invoice_list, inv_id=inv_id)

        # --- Organization/Branch access check ---
        invoice_org_id = invoice.org_id.org_id if invoice.org_id else None
        invoice_branch_id = invoice.branch_id.branch_id if invoice.branch_id else None
        if user.org_id != invoice_org_id or user.branch_id != invoice_branch_id:
            return JsonResponse({
                'success': False,
                'msg': 'এই ইনভয়েসটি আপনার প্রতিষ্ঠান বা শাখার আওতাধীন নয়। তাই আপনি এটি অ্যাক্সেস করতে পারবেন না।'
            })

        totals = first_item_totals(invoice)
        item = totals['item']

        invoicedtl_items = []
        if item:
            invoicedtl_items.append({
                'invdtl_id': item.invdtl_id,
                'item_no': item.item_id.item_no if item.item_id else '',
                'item_name': (item.item_id.item_name if item.item_id else item.item_name or '')
                             + (' (Return)' if item.is_return else ''),
                'is_return': item.is_return,
                'item_type': item.item_id.type_id.type_name if item.item_id and item.item_id.type_id else '',
                'item_w_dis': item.item_w_dis,
                'gross_dis': item.gross_dis,
                'vat_tax': item.gross_vat_tax,
                'sales_rate': item.sales_rate,
                'qty': item.qty,
                'canncelled_qty': item.is_cancel_qty,
                'cancel_reason': item.cancel_reason,
                'total_bill': totals['total_bill'],
                'total_dis': item.gross_dis,
                'cancel_bill': totals['cancel_bill'],
                'cancel_vat': totals['cancel_vat'],
                'cancel_gross_dis': totals['cancel_gross_dis'],
                'total_seller_carrying': totals['total_seller_carrying'],
                'total_buyer_carrying': totals['total_buyer_carrying'],
            })

        invoice_items = [{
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
        }]

        keys = ('collection_amt_sum', 'due_collection_amt_sum', 'adjust_collection_amt', 'refund_amt_sum',
                'grand_net_bill', 'grand_net_coll', 'net_due_amt', 'collection_mode', 'adjust_refund_amt_sum')
        payments_amt = [{k: totals[k] for k in keys}]

        if with_carrying_refund:
            # buyer's carrying cost: charged on the bill, already refunded, still refundable
            from item_pos.pos_return import buyer_carrying_info
            cc_charged, cc_back, cc_available = buyer_carrying_info(invoice)
            payments_amt[0].update(
                {'carrying_charged': cc_charged, 'carrying_back': cc_back, 'carrying_available': cc_available})

        context = {
            'invoice_items': invoice_items,
            'invoicedtl_data': invoicedtl_items,
            'payments_amt': payments_amt,
        }
        if with_delivery:
            context['delivery_dtls'] = first_item_delivery(invoice, item)

        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})


# ============================================= invoice cancel =============================================
# Invoice cancel data view
@login_required()
def invoiceCancelDetailsAPI(request, inv_id):
    return invoice_page_data(request, inv_id, with_delivery=True)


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

        # sudhu 1st item cancel kora jabe
        first = first_invoice_item(invoice)
        if first is None:
            raise ValueError('Invoice item not found')

        # 1) invoice detail cancel: page er "1 qty" cancel mane row ta puro cancel
        for invdtl_id, cancel_qty, reason in zip(invdtl_ids, net_cancel_qtys, cancel_reasons):
            if int(invdtl_id) != first.invdtl_id or float(cancel_qty or 0) <= 0:
                continue
            invdtl = invoicedtl_list.objects.select_for_update().get(invdtl_id=first.invdtl_id)
            if invdtl.is_return:
                # item-return rows are not cancelled (the return stays on the bill)
                continue
            sold_qty = float(invdtl.qty or 0)
            if sold_qty <= float(invdtl.is_cancel_qty or 0) + 1e-9:
                continue  # already cancelled
            invdtl.is_cancel_qty = sold_qty
            invdtl.cancel_reason = reason
            invdtl.ss_modifier = request.user
            invdtl.save()

        # 2) delivered qty cancel + stock back (1st item er sob delivery row, asol delivered qty)
        wanted = False
        for ch_id, cancel_qty in zip(chanaldtl_ids, delivery_cancel_qtys):
            if float(cancel_qty or 0) <= 0:
                continue
            if not delivery_Chalandtl_list.objects.filter(
                    chanaldtl_id=int(ch_id), inv_id=invoice, invdtl_id=first.invdtl_id).exists():
                raise ValueError(f'Delivery row {ch_id} is not for the 1st item')
            wanted = True

        if not wanted:
            return

        for delivery in delivery_Chalandtl_list.objects.select_for_update().filter(
                inv_id=invoice, invdtl_id=first.invdtl_id).order_by('chanaldtl_id'):
            deliver_qty = float(delivery.deliver_qty or 0)
            old_cancel = float(delivery.is_cancel_qty or 0)
            c = deliver_qty - old_cancel
            if c <= 1e-9:
                continue  # already cancelled (resubmit / second tab)

            delivery.is_cancel_qty = deliver_qty
            delivery.is_update = True
            delivery.ss_modifier = request.user
            delivery.save()

            # pasting delivery: the same share of its components goes back (the pasting item never left stock)
            if restore_on_cancel(delivery, c, request.user):
                continue

            sync_line(delivery.item_id, delivery.deliver_store, 0,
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

        # sudhu 1st item cancel kora jabe
        first = first_invoice_item(inv_id_instance)
        if first is None:
            raise ValueError('Invoice item not found')

        total_can_rate = 0
        for invdtl_id, cancel_qty, inv_cancel_reason in zip(invdtl_ids, net_cancel_qtys, cancel_reasons):
            if int(invdtl_id) != first.invdtl_id or float(cancel_qty or 0) <= 0:
                continue
            invoicedtl_instance = invoicedtl_list.objects.select_for_update().get(invdtl_id=first.invdtl_id)
            if invoicedtl_instance.is_return:
                # item-return rows are not cancelled (the return stays on the bill)
                continue

            sold_qty = float(invoicedtl_instance.qty or 0)
            old_cancel = float(invoicedtl_instance.is_cancel_qty or 0)
            if sold_qty <= old_cancel + 1e-9:
                continue  # already cancelled (resubmit / second tab)

            # page er "1 qty" cancel mane row ta puro cancel
            invoicedtl_instance.is_cancel_qty = sold_qty
            invoicedtl_instance.cancel_reason = inv_cancel_reason
            invoicedtl_instance.ss_modifier = request.user
            invoicedtl_instance.save()

            # taka 1 qty er hisabe
            total_can_rate += float(invoicedtl_instance.sales_rate or 0)

            # stock: asole joto qty ber hoyechilo toto ferot
            sync_line(invoicedtl_instance.item_id, invoicedtl_instance.store_id, 0,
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
    return invoice_page_data(request, inv_id, with_delivery=True)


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
    return invoice_page_data(request, inv_id)


# refund collection data view
@login_required()
def getRefundAmountDataAPI(request, inv_id):
    return invoice_page_data(request, inv_id, with_carrying_refund=True)


# save due refund collection
@login_required()
def saveDueCollectionAmountAPI(request):
    resp = {'status': 'failed', 'msg': 'Failed'}
    data = request.POST

    inv_id = resolve_invoice_pk(data.get('dueRef_searchID'))  # inv_no from the search box
    org_id = data.get('org_id_due')
    branch_id = data.get('branch_id_due')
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

    try:
        with transaction.atomic():

            invoice = invoice_list.objects.select_for_update().get(inv_id=inv_id)

            # due server e 1st item theke hisab hoy, page er value er upor nirvor na
            totals = first_item_totals(invoice)
            due_amt = totals['net_due_amt']
            item = totals['item']

            if due_amt == 0:
                return JsonResponse({'success': False, 'errmsg': 'This Invoice Has No Due ...'})
            if due_amt > 0 and collection_mode == 3:
                return JsonResponse({'success': False, 'errmsg': 'This Invoice refund not found. Need to Due Collection.'})
            if due_amt < 0 and collection_mode in (2, 4):
                return JsonResponse({'success': False, 'errmsg': 'This Invoice Needs to be refunded. Please Refund This Invoice.'})

            given_amt = data['given_amt'] if data['given_amt'].strip() else 0
            change_amt = data['change_amt'] if data['change_amt'].strip() else 0

            org_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)

            # gross discount sudhu 1st item e. page 1 qty er value pathay, table e puro row er value rakha hoy
            for invdtl_id, gross_dis in zip(invdtl_ids, gross_disc):
                if item is None or invdtl_id != item.invdtl_id:
                    continue
                if abs(gross_dis - item.gross_dis) < 0.001:
                    continue  # bodlay ni
                row = invoicedtl_list.objects.select_for_update().get(invdtl_id=invdtl_id)
                invoicedtl_list.objects.filter(invdtl_id=invdtl_id).update(
                    gross_dis=gross_dis * (abs(row.qty) or 1))

            # discount er por due er beshi taka neya jabe na
            new_due = first_item_totals(invoice)['net_due_amt']
            if payment_amt < 0 or payment_amt > abs(new_due) + 0.5 or (due_amt > 0 and new_due < 0):
                transaction.set_rollback(True)
                return JsonResponse({'success': False, 'errmsg': 'Amount is more than the due of the 1st item (%s Tk).' % new_due})

            # Create and save the payment record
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
                bank_name=data['bank_name'],
                remarks=data['remarks'],
                ss_creator=request.user,
                ss_modifier=request.user,
            )
            due_ref_payment.save()

            if due_amt > 0 and collection_mode == 2:
                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=org_instance,
                    branch_id=branch_instance,
                    defaults={
                        'on_hand_cash': 0,  # Initialize to 0 if a new record is created
                    }
                )

                if pay_mode == 1:
                    # Update the on_hand_cash by adding due_amt
                    cashOnHands.on_hand_cash = F('on_hand_cash') + payment_amt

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

    try:
        # due server e 1st item theke hisab hoy
        refund_amt = first_item_totals(invoice_list.objects.get(inv_id=inv_id))['net_due_amt']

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

        with transaction.atomic():

            invoice = invoice_list.objects.select_for_update().get(inv_id=inv_id)

            # 1st item er hisab er beshi taka deya / neya jabe na
            server_due = first_item_totals(invoice)['net_due_amt'] - carrying_back
            if payment_amt < 0 or payment_amt > abs(server_due) + 0.5 \
                    or (collection_mode == 3 and payment_amt > max(-server_due, 0) + 0.5):
                return JsonResponse({'success': False, 'errmsg': 'Amount is more than allowed for the 1st item (%s Tk).' % server_due})

            given_amt = data['given_amt_ref'] if data['given_amt_ref'].strip() else 0
            change_amt = data['change_amt_ref'] if data['change_amt_ref'].strip() else 0

            org_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)

            # Create and save the payment record
            due_ref_payment = payment_list(
                inv_id=invoice,
                pay_mode=data['pay_mode_ref'],
                collection_mode=data['pay_Collection_mode_ref'],
                pay_amt=payment_amt,
                given_amt=given_amt,
                change_amt=change_amt,
                card_info=data['card_info_ref'],
                pay_mob_number=data['pay_mob_number_ref'],
                pay_reference=data['pay_reference_ref'],
                bank_name=data['bank_name_ref'],
                remarks=data['remarks_ref'],
                cashout_charge=cashout_back,
                descriptions=('Carrying cost refund %s Tk' % carrying_back) if carrying_back > 0 else None,
                ss_creator=request.user,
                ss_modifier=request.user,
            )
            due_ref_payment.save()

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

                if pay_mode_ref == 1:
                    # Update the on_hand_cash by subs payment_amt (+ cash out charge given back)
                    cashOnHands.on_hand_cash = F('on_hand_cash') - payment_amt - cashout_back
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