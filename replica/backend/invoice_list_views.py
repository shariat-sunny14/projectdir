from datetime import datetime
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.http import require_POST
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from replica.backend.item_pick import pick_invoice_item
from replica.backend.display_caps import cap_buyer_rows
from deliver_chalan.models import delivery_Chalan_list
from organizations.models import organizationlst
from user_setup.models import access_list

User = get_user_model()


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


def calculate_first_item_invoice(invoice):
    """Invoice er sudhu sobcheye kom sales_rate er item (cancel / return bad) diye bill o payment hisab."""

    # sudhu oi ekta item, baki item calculation e asbe na
    picked = pick_invoice_item(invoice)
    details = [fix_qty_to_one(picked)] if picked else []
    payments = payment_list.objects.filter(inv_id=invoice)
    cost_buyer = cap_buyer_rows(rent_others_exps.objects.filter(inv_id=invoice, is_buyer=True))  # carrying 100 er beshi na

    # ---------- Bill calculation (1st item) ----------
    grand_total = sum(d.sales_rate * d.qty for d in details)
    grand_total_dis = round(sum(
        (d.item_w_dis / d.qty) * (d.qty - d.is_cancel_qty)
        if d.qty != 0 else 0 for d in details
    ), 2)
    grand_total_gross_dis = round(sum(
        (d.gross_dis / d.qty) * (d.qty - d.is_cancel_qty)
        if d.qty != 0 else 0 for d in details
    ), 2)
    total_discount_sum = round(grand_total_dis + grand_total_gross_dis, 2)
    grand_vat_tax = round(sum(
        (d.gross_vat_tax / d.qty) * (d.qty - d.is_cancel_qty)
        if d.qty != 0 else 0 for d in details
    ), 2)
    grand_cancel_amt = round(sum(d.sales_rate * d.is_cancel_qty for d in details), 2)
    total_cost_amt = sum(c.other_exps_amt for c in cost_buyer)

    total_net_bill = round(
        (grand_total + grand_vat_tax + total_cost_amt)
        - (total_discount_sum + grand_cancel_amt), 0
    )

    # ---------- Invoice er actual payment ----------
    paid = {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0}
    for p in payments:
        if p.collection_mode in paid:
            paid[p.collection_mode] += float(p.pay_amt)

    paid_in = paid["1"] + paid["2"] + paid["4"]
    actual_net_paid = paid_in - paid["3"]

    # ---------- 1st item er bill porjonto payment ----------
    shown_net_paid = min(max(actual_net_paid, 0), max(total_net_bill, 0))

    # Refund sudhu 1st item er cancel amount porjonto dekhabe
    total_refund_amt = min(paid["3"], max(grand_cancel_amt, 0), paid_in)
    shown_paid_in = min(shown_net_paid + total_refund_amt, paid_in)

    # Dekhano taka collection -> due collection -> adjust, ei order e vag hobe
    remaining = shown_paid_in
    shown = {}
    for mode in ("1", "2", "4"):
        shown[mode] = min(paid[mode], remaining)
        remaining -= shown[mode]

    total_payment_collection = round(shown_paid_in, 0)
    total_net_collection = total_payment_collection - total_refund_amt
    total_due_amount = round(total_net_bill - total_net_collection, 0)

    return {
        'grand_total': grand_total,
        'grand_total_dis': grand_total_dis,
        'grand_vat_tax': grand_vat_tax,
        'grand_cancel_amt': grand_cancel_amt,
        'total_net_bill': total_net_bill,
        'total_collection_amt': shown["1"],
        'total_due_collection': shown["2"],
        'total_refund_amt': total_refund_amt,
        'total_adjust_amt': shown["4"],
        'total_payment_collection': total_payment_collection,
        'grand_total_gross_dis': grand_total_gross_dis,
        'total_discount_sum': total_discount_sum,
        'total_due_amount': total_due_amount,
        'total_cost_amt': total_cost_amt,
    }


@login_required()
def invoice_listAPI(request):
    user = request.user

    if user.is_superuser:
        org_list = organizationlst.objects.filter(is_active=True)
    elif user.org_id is not None:
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id)
    else:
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

    return render(request, 'invoice_list/invoice_list.html', context)


@login_required()
@require_POST
def get_Invoice_listAPI(request):
    try:
        start_date = request.POST.get('inv_start')
        end_date = request.POST.get('inv_end')
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')
        search_phone = (request.POST.get('search_phone_no') or '').strip()

        invoices = invoice_list.objects.filter(org_id=org_id, branch_id=branch_id)

        if search_phone:
            invoices = invoices.filter(
                Q(mobile_number__icontains=search_phone) | Q(inv_no__icontains=search_phone)
            )
        else:
            if not (start_date and end_date):
                return JsonResponse({'error': 'Start date or end date is missing.'}, status=400)

            inv_start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            inv_end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
            invoices = invoices.filter(invoice_date__range=(inv_start_date, inv_end_date))

        combined_data = []

        for invoice in invoices:
            is_created = any(
                d.is_created for d in delivery_Chalan_list.objects.filter(inv_id=invoice)
            )

            row = {
                'invoice': {
                    'invoice_date': invoice.invoice_date,
                    'inv_id': invoice.inv_id,
                    'inv_no': invoice.inv_no or str(invoice.inv_id),
                    'customer_name': invoice.customer_name,
                    'gender': invoice.gender,
                    'mobile_number': invoice.mobile_number,
                    'is_carrcost_notapp': invoice.is_carrcost_notapp,
                    'is_modified': invoice.is_modified_item,
                    'is_created': is_created,
                },
            }
            row.update(calculate_first_item_invoice(invoice))
            combined_data.append(row)

        return JsonResponse({'invoices': combined_data}, status=200)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required()
def testingInvoiceListAPI(request):
    combined_data = []

    if request.method == "POST":
        start_date = request.POST.get('start_date')
        end_date = request.POST.get('end_date')

        if start_date and end_date:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

            invoices = invoice_list.objects.filter(invoice_date__range=(start_date, end_date))

            for invoice in invoices:
                first_item = pick_invoice_item(invoice)  # sobcheye kom sales_rate, cancel / return bad
                if first_item:
                    fix_qty_to_one(first_item)
                totals = calculate_first_item_invoice(invoice)

                combined_data.append({
                    'invoice': invoice,
                    'details': first_item,
                    'payment': payment_list.objects.filter(inv_id=invoice).first(),
                    'sales_rate_sum': first_item.sales_rate if first_item else 0,
                    'qty_sum': first_item.qty if first_item else 0,
                    'net_bill': totals['total_net_bill'],
                    'paid_amt': totals['total_payment_collection'] - totals['total_refund_amt'],
                    'due_amt': totals['total_due_amount'],
                })

    return render(request, 'invoice_list/testing_invoice_list.html', {'combined_data': combined_data})