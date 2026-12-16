import sys
import json
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField, IntegerField, Case, When, Value, CharField
from django.db import transaction
from datetime import date, datetime
from collections import defaultdict
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.core.exceptions import ObjectDoesNotExist
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from clients_transection.models import paymentsdtls
from po_receive.models import po_receive_details
from purchase_order.models import purchase_order_list, purchase_orderdtls
from item_setup.models import items
from po_return.models import po_return_details
from po_return_receive.models import po_return_received_details
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps, without_invoice_collection
from item_pos.invoice_no import resolve_invoice_pk
from G_R_N_with_without.models import without_GRN, without_GRNdtl
from registrations.models import in_registrations
from bank_statement.models import cash_on_hands
from supplier_setup.models import suppliers
from organizations.models import branchslist, organizationlst
from django.contrib.auth import get_user_model
User = get_user_model()



@login_required()
def regClientsCollectionManagerAPI(request):
    user = request.user

    if user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []
    
    if user.branch_id is not None:
            branch_options = branchslist.objects.filter(is_active=True, branch_id=user.branch_id).values('branch_id', 'branch_name')
    
    else:
        branch_options = []

    context = {
        'org_list': org_list,
        'branch_options': branch_options,
    }

    return render(request, 'reg_client_collections/reg_client_collections.html', context)


@login_required()
def getRegClientInvoiceDueStatusAPI(request):
    if request.method == "POST":
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')
        reg_id = request.POST.get('reg_id')  # Fetch reg_id from POST data

        try:
            invoices_qs = invoice_list.objects.filter(org_id=org_id, branch_id=branch_id, reg_id=reg_id)
            invoices = list(invoices_qs)

            # speed: lines, payments and buyer carrying costs of ALL these invoices are read in 3 queries
            # (was 3 queries per invoice). Grouped per invoice in pk order, so the totals are the same.
            inv_ids = invoices_qs.values('pk')  # sub-query, so no limit on how many invoices
            details_by_inv = defaultdict(list)
            payments_by_inv = defaultdict(list)
            costs_by_inv = defaultdict(list)
            if invoices:
                for d in invoicedtl_list.objects.filter(inv_id__in=inv_ids).order_by('pk'):
                    details_by_inv[d.inv_id_id].append(d)
                for p in payment_list.objects.filter(inv_id__in=inv_ids).order_by('pk'):
                    payments_by_inv[p.inv_id_id].append(p)
                for c in rent_others_exps.objects.filter(is_buyer=True, inv_id__in=inv_ids).order_by('pk'):
                    costs_by_inv[c.inv_id_id].append(c)

            combined_data = []

            for invoice in invoices:
                details = details_by_inv.get(invoice.inv_id, [])
                payment = payments_by_inv.get(invoice.inv_id, [])
                cost_buyer = costs_by_inv.get(invoice.inv_id, [])

                # Calculate totals
                grand_total = sum(detail.sales_rate * detail.qty for detail in details)
                grand_total_dis = round(sum(
                    (detail.item_w_dis / detail.qty) * (detail.qty - detail.is_cancel_qty)
                    for detail in details
                ), 2)
                grand_total_gross_dis = round(sum(
                    (detail.gross_dis / detail.qty) * (detail.qty - detail.is_cancel_qty)
                    for detail in details
                ), 2)
                total_discount_sum = round(grand_total_dis + grand_total_gross_dis, 2)

                grand_vat_tax = round(sum(
                    (detail.gross_vat_tax / detail.qty) * (detail.qty - detail.is_cancel_qty)
                    for detail in details
                ), 2)

                grand_cancel_amt = round(sum(
                    detail.sales_rate * detail.is_cancel_qty for detail in details
                ), 2)

                total_cost_amt = sum(buyer.other_exps_amt for buyer in cost_buyer)

                total_net_bill = round(
                    (grand_total + grand_vat_tax + total_cost_amt) - (total_discount_sum + grand_cancel_amt), 0
                )

                total_collection_amt = sum(float(pay.pay_amt) for pay in payment if pay.collection_mode == "1")
                total_due_collection = sum(float(pay.pay_amt) for pay in payment if pay.collection_mode == "2")
                total_refund_amt = sum(float(pay.pay_amt) for pay in payment if pay.collection_mode == "3")
                total_adjust_amt = sum(float(pay.pay_amt) for pay in payment if pay.collection_mode == "4")

                total_payment_collection = round(
                    total_collection_amt + total_due_collection + total_adjust_amt, 0
                )

                total_net_collection = total_payment_collection - total_refund_amt
                total_due_amount = round(total_net_bill - total_net_collection, 0)

                # Add invdtl_id list
                invdtl_ids = [detail.invdtl_id for detail in details]

                if total_due_amount > 0:
                    combined_data.append({
                        'invoice': {
                            'invoice_date': invoice.invoice_date,
                            'inv_id': invoice.inv_id,
                            'inv_no': invoice.inv_no or str(invoice.inv_id),
                        },
                        'invdtl_ids': invdtl_ids,
                        'grand_total': grand_total,
                        'grand_total_dis': grand_total_dis,
                        'grand_vat_tax': grand_vat_tax,
                        'grand_cancel_amt': grand_cancel_amt,
                        'total_net_bill': total_net_bill,
                        'total_collection_amt': total_collection_amt,
                        'total_due_collection': total_due_collection,
                        'total_refund_amt': total_refund_amt,
                        'total_adjust_amt': total_adjust_amt,
                        'total_payment_collection': total_payment_collection,
                        'grand_total_gross_dis': grand_total_gross_dis,
                        'total_discount_sum': total_discount_sum,
                        'total_due_amount': total_due_amount,
                        'total_cost_amt': total_cost_amt,
                    })

            return JsonResponse({'invoices': combined_data}, status=200)

        except Exception as e:
            return JsonResponse({'error': str(e)}, status=500)

    return JsonResponse({'error': 'Invalid request method.'}, status=405)



@login_required()
def regClientwiseDueInvoiceDetailsAPI(request):
    id = resolve_invoice_pk(request.GET.get('id')) or 0  # inv_no or inv_id

    sales = invoice_list.objects.filter(inv_id=id).first()
    transaction = {}
    for field in invoice_list._meta.get_fields():
        if field.related_model is None:
            transaction[field.name] = getattr(sales, field.name)
        if 'customer_name' in transaction:
            transaction['customer_name'] = transaction['customer_name']
        
        # Include related fields for `reg_id` and `org_id`
        transaction['reg_id'] = sales.reg_id.reg_id if sales.reg_id else 0
        transaction['org_id'] = sales.org_id.org_id if sales.org_id else 0
        transaction['first_name'] = sales.ss_creator.first_name if sales.ss_creator else 'Unknown'
        transaction['last_name'] = sales.ss_creator.last_name if sales.ss_creator else 'Unknown'

    ItemList = invoicedtl_list.objects.filter(inv_id=sales).all()
    carrying_cost_buyer = rent_others_exps.objects.filter(inv_id=sales, is_buyer=True).all()

    # Gross Total Amt. = qty * sales_rate - item_w_dis_sum = grand total
    grand_total = 0  # Initialize the grand_total
    grand_gross_dis = 0
    grand_gross_vat_tax = 0
    total_collection_amt = 0
    

    # Initialize the variables
    refund_amt_sum = 0
    adjust_amt_sum = 0
    total_net_collection = 0
    total_cost_buyer_amt = 0

    for item in ItemList:
        # Calculate the total bill for each item
        item.total_bill = (item.qty - item.is_cancel_qty) * item.sales_rate

        # individual discount
        item.item_wise_disc = (item.item_w_dis / item.qty) * (item.qty - item.is_cancel_qty)
        # total qty = qty - cancel qty
        item.qty_cancelQty = round(item.qty - item.is_cancel_qty, 2)

        item.Item_uom = item.item_uom_id.item_uom_name if item.item_uom_id else item.item_id.item_uom_id.item_uom_name

        # cancel item_w_dis amount
        item.item_w_dis_cancel_amt = (item.item_w_dis / item.qty) * item.is_cancel_qty

        # individual item total
        item.total_amount = (item.sales_rate * (item.qty - item.is_cancel_qty)) - (item.item_w_dis - item.item_w_dis_cancel_amt)
        grand_total += item.total_amount  # Add the item's total bill to the grand_total
        # print('total_amount', item.total_amount)

        # gross discount
        item.gross_dis_inv_amt = (item.gross_dis / item.qty) * item.is_cancel_qty
        item.total_gross_dis_with_calcel = item.gross_dis - item.gross_dis_inv_amt
        grand_gross_dis += item.total_gross_dis_with_calcel
        grand_gross_dis = round(grand_gross_dis, 3)

        # gross vat tax
        item.gross_vat_tax_inv_amt = (item.gross_vat_tax / item.qty) * item.is_cancel_qty
        item.total_gross_vat_tax_with_calcel = item.gross_vat_tax - item.gross_vat_tax_inv_amt
        grand_gross_vat_tax += item.total_gross_vat_tax_with_calcel
        grand_gross_vat_tax = round(grand_gross_vat_tax, 3)
    
    # carrying cost from buyer
    for cost_buyer in carrying_cost_buyer:
        cost_buyer_amt = cost_buyer.other_exps_amt
        total_cost_buyer_amt += cost_buyer_amt


    # grand_total + grand_gross_vat_tax - grand_gross_dis
    net_total_amt = (grand_total + grand_gross_vat_tax + total_cost_buyer_amt) - grand_gross_dis
    net_total_amt = round(net_total_amt, 1)
    

    context = {
        "transaction": transaction,
        "salesItems": ItemList,
        'grand_total': grand_total,
        "grand_gross_dis": grand_gross_dis,
        'grand_gross_vat_tax': grand_gross_vat_tax,
        'net_total_amt': net_total_amt,
        "total_collection_amt": total_collection_amt,
        "adjust_amt_sum": adjust_amt_sum,
        "refund_amt_sum": refund_amt_sum,
        "total_net_collection": total_net_collection,
        "total_cost_buyer_amt": total_cost_buyer_amt,
    }
    
    return render(request, 'reg_client_collections/due_invoice_detais_views.html', context)



PAY_MODE_NAMES = {1: 'Cash', 2: 'Check', 3: 'Debit Card', 4: 'Credit Card', 5: 'Bkash', 6: 'Nagad', 7: 'Upay', 8: 'UCash', 9: 'Bank Deposit'}
COLLECTION_REFUND = 3   # collection_mode 3 = refund (cash goes out), the rest bring money in
SUPPLIER_PAYMENT = 6    # paymentsdtls.pay_type of a supplier payment ('Payment' on the Supplier Clients Payments page)


def _cash_on_hand(org_id, branch_id):
    # the same "cash in the drawer now" figure the Day Close book and the bank deposit check use:
    # today's open day -> opening + cash in - cash out of the day; no open day -> the cash_on_hands balance
    try:
        from finance_accounts.cashdesk import cash_available
        return round(float(cash_available(getattr(org_id, 'pk', org_id), getattr(branch_id, 'pk', branch_id))), 2)
    except Exception as e:
        print('cash_available error:', e)
        return round(cash_on_hands.objects.balance(org_id, branch_id), 2)


@login_required()
def getRegClientCollCashOnHandAPI(request):
    """Cash on hand of the org + branch, shown beside the collection pay modes."""
    org_id = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')
    if not (org_id and str(org_id).isdigit() and branch_id and str(branch_id).isdigit()):
        return JsonResponse({'success': False, 'on_hand_cash': 0})
    return JsonResponse({'success': True, 'on_hand_cash': _cash_on_hand(int(org_id), int(branch_id))})


def _collection_mode_lines(pay_modes, total):
    """Pay mode lines sent by the page ([{pay_mode, amt, card_info, ...}]). Their sum must equal the
    collected total. Returns (lines, error)."""
    lines = []
    for pm in pay_modes or []:
        try:
            mode = int(pm.get('pay_mode') or 0)
            amt = round(float(pm.get('amt') or 0), 2)
        except (TypeError, ValueError):
            return None, 'Invalid pay mode amount.'
        if mode not in PAY_MODE_NAMES:
            return None, 'Invalid pay mode.'
        if amt <= 0:
            continue
        if any(l['mode'] == mode for l in lines):
            return None, 'The same pay mode is used twice.'
        cash = mode == 1
        lines.append({
            'mode': mode, 'amt': amt,
            'card_info': '' if cash else (pm.get('card_info') or ''),
            'pay_mob_number': '' if cash else (pm.get('pay_mob_number') or ''),
            'pay_reference': '' if cash else (pm.get('pay_reference') or ''),
            'bank_name': '' if cash else (pm.get('bank_name') or ''),
            'pay_account': '' if cash else (pm.get('pay_account') or ''),
        })
    if not lines:
        return None, 'Enter the amount of at least one pay mode.'
    got = round(sum(l['amt'] for l in lines), 2)
    if abs(got - round(total, 2)) > 0.009:
        return None, 'Pay mode amounts (%s) must add up to the collection amount (%s).' % (got, round(total, 2))
    return lines, None


@login_required()
@csrf_exempt
def saveRegClientDueCollectionAmtAPI(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'msg': 'Invalid request method.'})
    try:
        data = json.loads(request.body)
        due_invoice_data = data.get('dueInvoiceData', [])
        invoice_detail_data = data.get('invoiceDetailData', [])
        pay_modes = data.get('payModes')

        rows = []
        for invoice in due_invoice_data:
            pay_amt = round(float(invoice.get('pay_amt', 0.0) or 0), 2)
            if invoice.get('inv_id') and pay_amt > 0:
                rows.append((invoice, pay_amt))
        if not rows:
            return JsonResponse({'success': False, 'errmsg': 'Collection amount must be more than 0.'})

        first = rows[0][0]
        org_ids = first.get('org_ids', '')
        branch_ids = first.get('branch_ids', '')
        if not (org_ids and branch_ids):
            return JsonResponse({'success': False, 'errmsg': 'Please select organization and branch.'})
        organization_instance = organizationlst.objects.get(org_id=org_ids)
        branch_instance = branchslist.objects.get(branch_id=branch_ids)
        pay_type = int(first.get('pay_type', 0) or 0)
        comments = first.get('id_comments', '') or ''
        descriptions = first.get('id_descriptions', '') or ''
        supp_instance = None
        if first.get('supplier_ids'):
            supp_instance = suppliers.objects.filter(supplier_id=first.get('supplier_ids')).first()

        total = round(sum(a for _, a in rows), 2)
        if pay_modes is None:
            # old page: one pay mode for everything
            lines, err = _collection_mode_lines([{
                'pay_mode': first.get('pay_mode'), 'amt': total, 'card_info': first.get('card_info'),
                'pay_mob_number': first.get('pay_mob_number'), 'pay_reference': first.get('pay_reference'),
                'bank_name': first.get('bank_name'), 'pay_account': first.get('pay_account'),
            }], total)
        else:
            lines, err = _collection_mode_lines(pay_modes, total)
        if err:
            return JsonResponse({'success': False, 'errmsg': err})
        # Bank / Mobile Banking account of each pay mode (org / branch of the logged-in user)
        from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
        acc_org, acc_branch = user_org_branch(request.user, organization_instance.org_id, branch_instance.branch_id)
        for l in lines:
            try:
                l['bank'], l['mb'], label = resolve_pay_account(acc_org, acc_branch, l['mode'], l.get('pay_account'), required=True)
            except ValueError as e:
                return JsonResponse({'success': False, 'errmsg': '%s: %s' % (PAY_MODE_NAMES.get(l['mode'], ''), e)})
            if label:
                l['bank_name'] = label
        cash_total = round(sum(l['amt'] for l in lines if l['mode'] == 1), 2)
        is_refund = pay_type == COLLECTION_REFUND

        # supplier picked + GRN(s) ticked: the money handed to the supplier pays those GRN / purchase invoices
        # (saved on paymentsdtls.grn_ref, the same way the Supplier Clients Payments page does it)
        grn_queue, grn_count = [], 0
        grn_pays = data.get('grnPays') or []
        if grn_pays:
            if not supp_instance:
                return JsonResponse({'success': False, 'errmsg': 'Select the supplier of the ticked GRN(s).'})
            if is_refund:
                return JsonResponse({'success': False, 'errmsg': 'A refund can not pay supplier GRNs.'})
            from credit_management.views import supplier_grn_dues
            dues = {r['wo_grn_id']: r for r in supplier_grn_dues(organization_instance.org_id, supp_instance.supplier_id)}
            seen = set()
            for gp in grn_pays:
                try:
                    gid = int(gp.get('wo_grn_id'))
                    amt = round(float(gp.get('amt') or 0), 2)
                except (TypeError, ValueError):
                    return JsonResponse({'success': False, 'errmsg': 'Invalid GRN payment amount.'})
                if amt <= 0:
                    continue
                if gid in seen:
                    return JsonResponse({'success': False, 'errmsg': 'The same GRN is ticked twice. Please reload the page.'})
                seen.add(gid)
                row = dues.get(gid)
                if not row:
                    return JsonResponse({'success': False, 'errmsg': 'GRN not found for this supplier (or not approved).'})
                if amt > row['due'] + 0.009:
                    return JsonResponse({'success': False, 'errmsg': 'GRN %s: pay amount %s is more than its due %s.' % (row['wo_grn_no'], amt, row['due'])})
                grn_queue.append([row, amt])
            if grn_queue:
                # the GRNs share the collection amount: never more than it; whatever is left over after the
                # ticked GRNs is saved as an extra (general) supplier payment
                grn_total = round(sum(a for _, a in grn_queue), 2)
                if grn_total > total + 0.009:
                    return JsonResponse({'success': False, 'errmsg':
                        'GRN pay amounts (%s) can not be more than the collection amount (%s).' % (grn_total, total)})
                grn_count = len(grn_queue)

        def _supplier_parts(amount):
            """Split one supplier payment part over the ticked GRNs in order -> [(grn row or None, amount)]."""
            if not grn_queue:
                return [(None, amount)]
            out, need = [], round(amount, 2)
            while need > 0.009 and grn_queue:
                g = grn_queue[0]
                take = round(min(need, g[1]), 2)
                out.append((g[0], take))
                need = round(need - take, 2)
                g[1] = round(g[1] - take, 2)
                if g[1] <= 0.009:
                    grn_queue.pop(0)
            if need > 0.009:   # collection left over after the ticked GRNs: extra (general) supplier payment
                out.append((None, need))
            return out
        # supplier picked: the client's money is handed straight to that supplier (saved as a supplier payment too),
        # so cash comes in and goes out at once and the cash on hand does not change
        if supp_instance:
            cash_total = 0

        with transaction.atomic():
            cashOnHands = None
            if cash_total > 0:
                cashOnHands, _ = cash_on_hands.objects.get_or_create(
                    org_id=organization_instance, branch_id=branch_instance, defaults={'on_hand_cash': 0})
                # lock today's row so two refunds at once can not both pass the check
                cashOnHands = cash_on_hands.objects.select_for_update().get(pk=cashOnHands.pk)
                if is_refund:
                    on_hand = _cash_on_hand(organization_instance, branch_instance)
                    if cash_total > on_hand + 0.009:
                        return JsonResponse({'success': False, 'errmsg':
                            'Cash %.2f Tk is more than the cash on hand %.2f Tk. Refund the rest by another pay mode.' % (cash_total, on_hand)})

            # spread the pay modes over the ticked invoices in order: each saved row = one invoice + one pay mode
            li, left_in_line = 0, lines[0]['amt']
            for invoice, inv_amt in rows:
                inv_instance = invoice_list.objects.get(inv_id=invoice.get('inv_id'))
                need = inv_amt
                while need > 0.009 and li < len(lines):
                    line = lines[li]
                    part = round(min(need, left_in_line), 2)
                    payment_list.objects.create(
                        inv_id=inv_instance,
                        pay_mode=line['mode'],
                        collection_mode=pay_type,
                        pay_amt=part,
                        remarks=comments,
                        card_info=line['card_info'],
                        pay_mob_number=line['pay_mob_number'],
                        pay_reference=line['pay_reference'],
                        bank_name=line['bank_name'],
                        bank_id=line.get('bank'),
                        mb_account_id=line.get('mb'),
                        descriptions=descriptions,
                        ss_creator=request.user,
                        ss_modifier=request.user,
                    )
                    if supp_instance:
                        for g, g_amt in _supplier_parts(part):
                            desc = descriptions
                            if g is not None:
                                note = 'GRN %s%s' % (g['wo_grn_no'], (' / Inv ' + g['invoice_no']) if g['invoice_no'] else '')
                                desc = (note + (': ' + descriptions if descriptions else ''))[:255]
                            paymentsdtls.objects.create(
                                org_id=organization_instance,
                                branch_id=branch_instance,
                                supplier_id=supp_instance,
                                grn_ref=g['wo_grn_id'] if g is not None else None,
                                is_reg_client=False,
                                is_supplier_party=True,
                                pay_amount=g_amt,
                                descriptions=desc,
                                pay_mode=line['mode'],
                                # supplier side of the hand-over is a supplier Payment (6), the same as the
                                # Supplier Clients Payments page; the client side above stays a Due Collection (2)
                                pay_type=SUPPLIER_PAYMENT,
                                comments=comments,
                                card_info=line['card_info'],
                                pay_mob_number=line['pay_mob_number'],
                                pay_reference=line['pay_reference'],
                                bank_name=line['bank_name'],
                                bank_id=line.get('bank'),
                                mb_account_id=line.get('mb'),
                                ss_creator=request.user,
                                ss_modifier=request.user,
                            )
                    need = round(need - part, 2)
                    left_in_line = round(left_in_line - part, 2)
                    if left_in_line <= 0.009:
                        li += 1
                        left_in_line = lines[li]['amt'] if li < len(lines) else 0

            # cash collected comes into today's cash on hand; a cash refund goes out of it
            if cashOnHands is not None:
                delta = -cash_total if is_refund else cash_total
                cash_on_hands.objects.filter(pk=cashOnHands.pk).update(on_hand_cash=F('on_hand_cash') + delta)

            # Save data into invoicedtl_list and sum gross_dis
            for detail in invoice_detail_data:
                invdtl_id = detail.get('invdtl_id')
                gross_dis = detail.get('gross_dis')
                if invdtl_id and gross_dis is not None:
                    invoicedtl_list.objects.filter(invdtl_id=invdtl_id).update(gross_dis=F('gross_dis') + gross_dis)

        used = ', '.join('%s %s' % (PAY_MODE_NAMES[l['mode']], l['amt']) for l in lines)
        return JsonResponse({'success': True, 'msg': 'Data saved successfully!' + (' (%s GRN paid)' % grn_count if grn_count else '')
                             + (' - ' + used if len(lines) > 1 else '')})

    except Exception as e:
        return JsonResponse({'success': False, 'errmsg': str(e), 'errors': str(e)})


# ====================== without invoice due collection or manual collections ======================

@login_required()
def withoutInvCollectionManagerAPI(request):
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

    return render(request, 'without_inv_collection/without_inv_collection.html', context)


# Carrying Payment Bill view
@login_required()
def saveWithoutInvoiceCollectionAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    org_id = data.get('org')
    branch_id = data.get('branchs')
    reg_id = data.get('reg_id')
    try:
        collection_amounts = round(float(data.get('collection_amount') or 0), 2)
    except (TypeError, ValueError):
        collection_amounts = 0
    if collection_amounts <= 0:
        resp['errmsg'] = 'Enter the collection amount.'
        return JsonResponse(resp)

    # pay mode lines: new page sends pm_mode[] / pm_amount[] ..., an old page one pay_mode for the whole amount
    modes = data.getlist('pm_mode[]')
    if modes:
        cols = [data.getlist(k) for k in ('pm_amount[]', 'pm_card_info[]', 'pm_mob_number[]', 'pm_reference[]', 'pm_bank_name[]')]
        if any(len(c) != len(modes) for c in cols):
            resp['errmsg'] = 'Pay mode rows do not match. Please reload the page.'
            return JsonResponse(resp)
        accs = data.getlist('pm_account[]')
        if len(accs) != len(modes):
            accs = [''] * len(modes)
        raw = [{'pay_mode': m, 'amt': cols[0][i], 'card_info': cols[1][i], 'pay_mob_number': cols[2][i],
                'pay_reference': cols[3][i], 'bank_name': cols[4][i], 'pay_account': accs[i]} for i, m in enumerate(modes)]
    else:
        raw = [{'pay_mode': data.get('pay_mode'), 'amt': collection_amounts, 'card_info': data.get('card_info'),
                'pay_mob_number': data.get('pay_mob_number'), 'pay_reference': data.get('pay_reference'),
                'bank_name': data.get('bank_name')}]
    lines, err = _collection_mode_lines(raw, collection_amounts)
    if err:
        resp['errmsg'] = err
        return JsonResponse(resp)
    # Bank / Mobile Banking account of each pay mode (org / branch of the logged-in user)
    from bank_setup.pay_accounts import resolve_pay_account, user_org_branch
    acc_org, acc_branch = user_org_branch(request.user, org_id, branch_id)
    for l in lines:
        try:
            l['bank'], l['mb'], label = resolve_pay_account(acc_org, acc_branch, l['mode'], l.get('pay_account'), required=True)
        except ValueError as e:
            resp['errmsg'] = '%s: %s' % (PAY_MODE_NAMES.get(l['mode'], ''), e)
            return JsonResponse(resp)
        if label:
            l['bank_name'] = label
    pay_type = data.get('pay_type')
    is_refund = str(pay_type) == str(COLLECTION_REFUND)
    cash_total = round(sum(l['amt'] for l in lines if l['mode'] == 1), 2)

    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)
            branch_instance = branchslist.objects.get(branch_id=branch_id)
            # Handle reg_id properly
            reg_instance = None
            if reg_id and reg_id.isdigit():  # Ensure it's a valid number
                reg_instance = in_registrations.objects.get(reg_id=int(reg_id))

            cashOnHands = None
            if cash_total > 0:
                cashOnHands, _ = cash_on_hands.objects.get_or_create(
                    org_id=organization_instance, branch_id=branch_instance, defaults={'on_hand_cash': 0})
                cashOnHands = cash_on_hands.objects.select_for_update().get(pk=cashOnHands.pk)
                if is_refund:   # only cash going out is limited by the cash on hand
                    on_hand = _cash_on_hand(organization_instance, branch_instance)
                    if cash_total > on_hand + 0.009:
                        resp['errmsg'] = 'Cash %.2f Tk is more than the cash on hand %.2f Tk. Refund the rest by another pay mode.' % (cash_total, on_hand)
                        return JsonResponse(resp)

            # one saved row per pay mode, all with the same customer details
            for line in lines:
                without_inv_coll = without_invoice_collection()
                without_inv_coll.org_id = organization_instance
                without_inv_coll.branch_id = branch_instance
                without_inv_coll.reg_id = reg_instance
                without_inv_coll.collection_mode = line['mode']
                without_inv_coll.collection_type = pay_type
                without_inv_coll.collection_amt = line['amt']
                without_inv_coll.customer_name = data.get('customer_name')
                without_inv_coll.gender = data.get('gender')
                without_inv_coll.customer_mobile = data.get('mobile_number')
                without_inv_coll.house_no = data.get('house_no')
                without_inv_coll.floor_no = data.get('floor_no')
                without_inv_coll.road_no = data.get('road_no')
                without_inv_coll.sector_no = data.get('sector_no')
                without_inv_coll.area = data.get('area')
                without_inv_coll.order_no = data.get('order_no')
                without_inv_coll.side_office_factory = data.get('side_off_factory')
                without_inv_coll.address = data.get('address')
                without_inv_coll.emergency_person = data.get('emergency_person')
                without_inv_coll.emergency_phone = data.get('emergency_phone')
                without_inv_coll.descriptions = data.get('descriptions')
                without_inv_coll.comments = data.get('comments')
                without_inv_coll.card_info = line['card_info']
                without_inv_coll.mobile_number = line['pay_mob_number']
                without_inv_coll.reference = line['pay_reference']
                without_inv_coll.bank_name = line['bank_name']
                without_inv_coll.bank_id = line.get('bank')
                without_inv_coll.mb_account_id = line.get('mb')
                without_inv_coll.ss_creator = request.user
                without_inv_coll.ss_modifier = request.user
                without_inv_coll.save()

            # cash collected comes into today's cash on hand (a cash refund would go out of it)
            if cashOnHands is not None:
                delta = -cash_total if is_refund else cash_total
                cash_on_hands.objects.filter(pk=cashOnHands.pk).update(on_hand_cash=F('on_hand_cash') + delta)

            used = ', '.join('%s %s' % (PAY_MODE_NAMES[l['mode']], l['amt']) for l in lines)
            resp['success'] = True
            resp['msg'] = 'Saved successfully' + (' - ' + used if len(lines) > 1 else '')
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)


@login_required()
def listsOfWithoutInvoiceCollectionAPI(request):
    user = request.user

    if user.is_superuser:
        # If the user is a superuser, retrieve all organizations
        org_list = organizationlst.objects.filter(is_active=True).all()
    elif user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(
            is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    context = {
        'org_list': org_list,
    }
    return render(request, 'without_inv_collection/without_inv_collection_lists.html', context)


@login_required()
def getWithoutInvoiceCollectionDataAPI(request):
    # Retrieve filter parameters from the frontend
    org_id_wise_filter = request.GET.get('org_id')
    branch_id_wise_filter = request.GET.get('branch_id')
    start_date_wise_filter = request.GET.get('start_date')
    end_date_wise_filter = request.GET.get('end_date')

    filter_kwargs = Q()

    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)

    if branch_id_wise_filter:
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)

    if start_date_wise_filter and end_date_wise_filter:
        try:
            start_date = datetime.strptime(start_date_wise_filter, '%Y-%m-%d')
            end_date = datetime.strptime(end_date_wise_filter, '%Y-%m-%d')
            filter_kwargs &= Q(coll_date__range=(start_date, end_date))
        except ValueError:
            return JsonResponse({'error': 'Invalid date format'}, status=400)

    woinvcoll_data = without_invoice_collection.objects.filter(filter_kwargs)

    woinvcollData = [
        {
            'wo_coll_id': woinvcoll.wo_coll_id,
            'coll_date': woinvcoll.coll_date.strftime('%d-%m-%Y') if woinvcoll.coll_date else None,
            'org_id': woinvcoll.org_id.org_id if woinvcoll.org_id else None,
            'org_name': woinvcoll.org_id.org_name if woinvcoll.org_id else None,
            'branch_id': woinvcoll.branch_id.branch_id if woinvcoll.branch_id else None,
            'branch_name': woinvcoll.branch_id.branch_name if woinvcoll.branch_id else None,
            'reg_id': woinvcoll.reg_id.reg_id if woinvcoll.reg_id else None,
            'customer_name': woinvcoll.reg_id.full_name if woinvcoll.reg_id else woinvcoll.customer_name,
            'customer_mobile': woinvcoll.reg_id.mobile_number if woinvcoll.reg_id else woinvcoll.customer_mobile,
            'collection_amt': woinvcoll.collection_amt,
            'collection_mode': woinvcoll.collection_mode,
            'collection_type': woinvcoll.collection_type,
            'house_no': woinvcoll.house_no,
            'floor_no': woinvcoll.floor_no,
            'road_no': woinvcoll.road_no,
            'sector_no': woinvcoll.sector_no,
            'area': woinvcoll.area,
            'order_no': woinvcoll.order_no,
            'side_office_factory': woinvcoll.side_office_factory,
            'address': woinvcoll.address,
            'emergency_person': woinvcoll.emergency_person,
            'emergency_phone': woinvcoll.emergency_phone,
            'descriptions': woinvcoll.descriptions,
        }
        for woinvcoll in woinvcoll_data
    ]

    return JsonResponse({'woinvcoll_val': woinvcollData})


@login_required()
def getDeleteWithoutInvCollModelAPI(request):
    woinvcoll_data = {}
    if request.method == 'GET':
        data = request.GET
        wo_coll_id = ''
        if 'wo_coll_id' in data:
            wo_coll_id = data['wo_coll_id']
        if wo_coll_id.isnumeric() and int(wo_coll_id) > 0:
            woinvcoll_data = without_invoice_collection.objects.filter(wo_coll_id=wo_coll_id).first()

    context = {
        'woinvcoll_data': woinvcoll_data,
    }
    return render(request, 'without_inv_collection/without_inv_coll_delete_confirm.html', context)


@login_required()
@method_decorator(csrf_exempt, name='dispatch')
@require_http_methods(["DELETE"])
def withoutInvCollectionDtlDeleteAPI(request, wo_coll_id):
    try:
        # Try to get data from JSON body first
        try:
            data = json.loads(request.body)
            org_id = data.get('org_id')
            branch_id = data.get('branch_id')
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'errmsg': 'Invalid JSON body.'}, status=400)

        if not org_id or not branch_id:
            return JsonResponse({'success': False, 'errmsg': 'Missing org_id or branch_id.'}, status=400)

        # Fetch the payment details entry
        woinvcoll_DtlIDs = without_invoice_collection.objects.filter(wo_coll_id=wo_coll_id).first()

        if not woinvcoll_DtlIDs:
            return JsonResponse({'success': False, 'errmsg': f'Payments details with ID {wo_coll_id} not found.'}, status=404)

        # Retrieve values before deletion
        collection_mode = woinvcoll_DtlIDs.collection_mode
        collection_amt = woinvcoll_DtlIDs.collection_amt
        coll_date = woinvcoll_DtlIDs.coll_date
        present_date = date.today()
        
        if present_date == coll_date:
            # Handle cash payment case
            if collection_mode == "1" and collection_amt:  # Assuming "1" represents cash payments
                cashOnHands, created = cash_on_hands.objects.get_or_create(
                    org_id=org_id,
                    branch_id=branch_id,
                    defaults={'on_hand_cash': 0}
                )

                # Update the on_hand_cash value
                cashOnHands.on_hand_cash = F('on_hand_cash') - collection_amt
                cashOnHands.save(update_fields=['on_hand_cash'])

            # Delete the payment record
            woinvcoll_DtlIDs.delete()

            return JsonResponse({'success': True, 'msg': 'Successfully deleted'})
        else:
            return JsonResponse({'success': False, 'errmsg': 'Only Present Date Collection Transaction Can Be Deleted...'}, status=400)

    except Exception as e:
        return JsonResponse({'success': False, 'errmsg': f'Error occurred: {str(e)}'}, status=500)