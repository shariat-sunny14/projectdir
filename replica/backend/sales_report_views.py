from django.shortcuts import render
from django.http import JsonResponse
from django.db.models import Prefetch
from collections import defaultdict
from datetime import datetime
from django.contrib.auth.decorators import login_required
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from replica.backend.item_pick import pick_invoice_items
from replica.backend.display_caps import cap_buyer_rows
from organizations.models import branchslist, organizationlst
from user_setup.models import access_list
from django.contrib.auth import get_user_model
User = get_user_model()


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


def first_items(inv_ids):
    """{inv_id: sobcheye kom sales_rate er item, qty 1}. Cancel ar return item bad."""
    return {inv_id: fix_qty_to_one(row) for inv_id, row in pick_invoice_items(inv_ids).items()}


def first_item_payments(payments):
    """Payment gulo 1st item er bill porjonto cap kore. Database e save hoy na.

    Invoice er sob tarikh er payment age theke porpor dhora hoy, tarpor sudhu
    chaoa payment gulo (date range) return hoy."""
    selected = list(payments)
    inv_ids = {p.inv_id_id for p in selected if p.inv_id_id}
    if not inv_ids:
        return []

    items_map = first_items(inv_ids)

    carrying_all, carrying_charged = defaultdict(float), defaultdict(float)
    for c in cap_buyer_rows(rent_others_exps.objects.filter(inv_id__in=inv_ids, is_buyer=True)):  # carrying 100 er beshi na
        carrying_all[c.inv_id_id] += float(c.other_exps_amt or 0)
        if (c.other_exps_amt or 0) > 0:  # minus row = carrying cost ferot
            carrying_charged[c.inv_id_id] += float(c.other_exps_amt)

    limits = {}
    for inv_id in inv_ids:
        item = items_map.get(inv_id)
        gross = net_item = 0
        if item:
            gross = item.sales_rate * item.qty - item.item_w_dis + item.gross_vat_tax - item.gross_dis
            net_item = gross * (item.qty - item.is_cancel_qty) / item.qty
        gross_bill = max(round(gross + carrying_charged[inv_id], 0), 0)
        net_bill = round(net_item + carrying_all[inv_id], 0)
        limits[inv_id] = (gross_bill, max(gross_bill - net_bill, 0))

    paid_in, refunded, adjusted = defaultdict(float), defaultdict(float), defaultdict(float)
    shown = {}
    for p in payment_list.objects.filter(inv_id__in=inv_ids).order_by('pk'):
        inv_id = p.inv_id_id
        gross_bill, cancelled = limits[inv_id]
        amt = float(p.pay_amt or 0)
        mode = str(p.collection_mode).strip()
        if mode in ('1', '2', '4'):
            amt = min(amt, max(gross_bill - paid_in[inv_id], 0))
            paid_in[inv_id] += amt
        elif mode == '3':
            amt = max(min(amt, cancelled - refunded[inv_id], paid_in[inv_id] - refunded[inv_id]), 0)
            refunded[inv_id] += amt
        elif mode == '5':
            amt = max(min(amt, cancelled - adjusted[inv_id]), 0)
            adjusted[inv_id] += amt
        shown[p.pk] = amt

    result = []
    for p in selected:
        if p.pk not in shown:
            continue
        amt = shown[p.pk]
        if amt == 0 and float(p.pay_amt or 0) != 0:
            continue  # 1st item er bill age-i puron
        p.pay_amt = amt
        result.append(p)
    return result


@login_required()
def salesReportAPI(request):
    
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

    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()
    
    context = {
        'org_list': org_list,
        'billingBtn_access': billingBtn_access
    }

    return render(request, 'replica/sale_report/sales_report.html', context)


@login_required()
def salesDetailsReportManagerAPI(request):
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

    return render(request, 'replica/sale_report/sales_dtls_report.html', context)

@login_required()
def duesDetailsReportManagerAPI(request):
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

    return render(request, 'replica/due_report/dues_dtls_report.html', context)


@login_required()
def getSalesReportManagerAPI(request):
    start_from = None
    end_from = None

    # Initialize the grand total
    all_grand_total = 0
    all_grand_vat_tax = 0
    all_grand_cancel_amt = 0
    all_total_net_bill = 0
    all_total_discount_sum = 0
    grand_total_cost_amt = 0

    combined_data = []

    if request.method == "POST":
        start_from = request.POST.get('start_from')
        end_from = request.POST.get('end_from')
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')

        # Parse the dates from the request POST data
        start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
        end_from = datetime.strptime(end_from, '%Y-%m-%d').date()

        # Fetch the organization and branch details
        organization = organizationlst.objects.filter(org_id=org_id).first()
        branch = branchslist.objects.filter(branch_id=branch_id).first()

        # Query data from your models
        invoices = invoice_list.objects.filter(invoice_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id).all()
        carrying_cost_buyer = rent_others_exps.objects.filter(is_buyer=True, org_id=org_id, branch_id=branch_id).all()

        # sudhu 1st item (qty 1)
        items_map = first_items([invoice.pk for invoice in invoices])

        for invoice in invoices:
            details = [items_map[invoice.pk]] if invoice.pk in items_map else []
            cost_buyer = cap_buyer_rows(carrying_cost_buyer.filter(inv_id=invoice))  # carrying 100 er beshi na

            # Initialize invoice-wise totals
            grand_total = 0
            grand_total_dis = 0
            grand_vat_tax = 0
            grand_cancel_amt = 0
            refund_amt_sum = 0
            total_collection_amt = 0
            total_due_amt = 0
            grand_total_gross_dis = 0
            total_discount_sum = 0
            total_cost_amt = 0

            # Dictionary to store details by invoice ID
            inv_details = {}

            for invdtl in details:
                # Use the correct structure for inv_id
                inv_id = invdtl.inv_id.inv_id  # Assuming inv_id is a field in invdtl

                # Initialize list for each inv_id if not already present
                if inv_id not in inv_details:
                    inv_details[inv_id] = []

                # Append item details to the list under each inv_id
                inv_details[inv_id].append({
                    'item_id': invdtl.item_id.item_id if invdtl.item_id else '',
                    'item_name': invdtl.item_id.item_name if invdtl.item_id else invdtl.item_name,
                    'sales_rate': invdtl.sales_rate,
                    'qty': invdtl.qty,
                    'uom': invdtl.item_id.item_uom_id.item_uom_name if invdtl.item_id and invdtl.item_id.item_uom_id else '',
                })

            for buyer in cost_buyer:
                cost_amt = buyer.other_exps_amt
                total_cost_amt += cost_amt

            # Item rate over invoice items
            item_total = sum(detail.sales_rate * detail.qty for detail in details)
            grand_total += item_total

            # Discount calculation
            item_w_dis = sum(((detail.item_w_dis / detail.qty) * (detail.qty - detail.is_cancel_qty)) for detail in details)

            grand_total_dis += item_w_dis
            grand_total_dis = round(grand_total_dis, 2)

            total_gross_dis = sum(((detail.gross_dis / detail.qty) * (detail.qty - detail.is_cancel_qty)) for detail in details)

            grand_total_gross_dis += total_gross_dis
            grand_total_gross_dis = round(grand_total_gross_dis, 2)

            total_discount_sum = grand_total_dis + grand_total_gross_dis
            total_discount_sum = round(total_discount_sum, 2)

            # VAT tax calculation
            item_wise_total_vat_tax = sum(((detail.gross_vat_tax / detail.qty) * (detail.qty - detail.is_cancel_qty)) for detail in details)

            grand_vat_tax += item_wise_total_vat_tax
            grand_vat_tax = round(grand_vat_tax, 2)

            # Cancel amount calculation
            total_item_cancel_amt = sum(detail.sales_rate * detail.is_cancel_qty for detail in details)
            grand_cancel_amt += total_item_cancel_amt

            # Calculate total net bill for this invoice
            total_net_bill = ((grand_total + grand_vat_tax + total_cost_amt) - (total_discount_sum + grand_cancel_amt))
            total_net_bill = round(total_net_bill, 2)

            # Append invoice-wise data to the combined_data list
            combined_data.append({
                'invoice': invoice.inv_id,
                'invoice_date': invoice.invoice_date,
                'customer_name': invoice.customer_name,
                'gender': invoice.gender,
                'mobile_number': invoice.mobile_number,
                'grand_total': grand_total,
                'total_cost_amt': + total_cost_amt,
                'grand_total_dis': grand_total_dis,
                'grand_vat_tax': grand_vat_tax,
                'grand_cancel_amt': grand_cancel_amt,
                'refund_amt_sum': refund_amt_sum,
                'total_net_bill': total_net_bill,
                'total_collection_amt': total_collection_amt,
                'total_due_amt': total_due_amt,
                'grand_total_gross_dis': grand_total_gross_dis,
                'total_discount_sum': total_discount_sum,
                'inv_details': inv_details.get(invoice.inv_id, []),
            })

            # Update the all_grand totals
            all_grand_total += grand_total
            all_grand_vat_tax += grand_vat_tax
            all_grand_cancel_amt += grand_cancel_amt
            all_total_net_bill += total_net_bill
            all_total_discount_sum += total_discount_sum
            grand_total_cost_amt += total_cost_amt

        data = {
            'combined_data': combined_data,
            'all_grand_total': all_grand_total,
            'grand_total_cost_amt': grand_total_cost_amt,
            'all_total_discount_sum': all_total_discount_sum,
            'all_grand_vat_tax': all_grand_vat_tax,
            'all_grand_cancel_amt': all_grand_cancel_amt,
            'all_total_net_bill': all_total_net_bill,
            # org and branch info
            'start_from': start_from,
            'end_from': end_from,
            'org_name': organization.org_name if organization else '',
            'org_address': organization.address if organization else '',
            'org_email': organization.email if organization else '',
            'org_website': organization.website if organization else '',
            'org_hotline': organization.hotline if organization else '',
            'org_fax': organization.fax if organization else '',
            'branch_name': branch.branch_name if branch else '',
        }
        return JsonResponse(data)

    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)
    


# # due report
@login_required()
def dueReportAPI(request):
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

    billingBtn_access = access_list.objects.filter(
        user_id=user,
        feature_id__feature_page_link='BILLINGFORMACCESSBTN',
        is_active=True
    ).exists()
    
    context = {
        'org_list': org_list,
        'billingBtn_access': billingBtn_access
    }

    return render(request, 'replica/due_report/due_report.html', context)

@login_required()
def getDueReportManagerAPI(request):
    start_from = None
    end_from = None

    # Initialize the grand total
    all_total_sales = 0
    all_grand_vat_tax = 0
    all_grand_cancel_amt = 0
    all_total_net_bill = 0
    all_total_discount_sum = 0
    grand_total_collection = 0
    grand_total_due_collection = 0
    grand_total_net_collection = 0
    total_collection = 0
    total_due_collection = 0
    total_grand_collection = 0
    total_refund_collection = 0
    grand_total_refund_collection = 0
    grand_total_dues = 0
    grand_total_cost_amt = 0

    combined_data = []

    if request.method == "POST":
        start_from = request.POST.get('start_from')
        end_from = request.POST.get('end_from')
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')
        # Customer type: 'all' (default) / 'register' / 'non_register'.
        # Register = the bill is linked to a registration (reg_id). Non register = walk-in bill without
        # reg_id; name/mobile come from the invoice itself. (The is_register / is_non_register flags
        # are not reliable on saved bills, so reg_id decides.)
        customer_type = (request.POST.get('customer_type') or 'all').strip().lower()

        # Parse the dates from the request POST data
        start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
        end_from = datetime.strptime(end_from, '%Y-%m-%d').date()

        # Fetch the organization and branch details
        organization = organizationlst.objects.filter(org_id=org_id).first()
        branch = branchslist.objects.filter(branch_id=branch_id).first()

        # Query data from your models with prefetch_related for optimization
        invoices = invoice_list.objects.filter(
            invoice_date__range=(start_from, end_from), 
            org_id=org_id, 
            branch_id=branch_id
        )
        if customer_type == 'register':
            invoices = invoices.filter(reg_id__isnull=False)
        elif customer_type == 'non_register':
            invoices = invoices.filter(reg_id__isnull=True)
        else:
            customer_type = 'all'

        invoices = list(invoices.order_by('invoice_date', 'inv_id').prefetch_related(
            Prefetch(
                'rent_others_exps_set',
                queryset=rent_others_exps.objects.filter(is_buyer=True),
                to_attr='cost_buyer'
            )
        ))

        # sudhu 1st item (qty 1), ar payment oi item er bill porjonto
        inv_ids = [invoice.pk for invoice in invoices]
        items_map = first_items(inv_ids)
        payments_map = defaultdict(list)
        for pay in first_item_payments(payment_list.objects.filter(inv_id__in=inv_ids)):
            payments_map[pay.inv_id_id].append(pay)

        for invoice in invoices:
            details = [items_map[invoice.pk]] if invoice.pk in items_map else []
            payments = payments_map.get(invoice.pk, [])
            cost_buyer = cap_buyer_rows(invoice.cost_buyer)  # carrying 100 er beshi na

            # Initialize invoice-wise totals
            total_sales = 0
            grand_total_dis = 0
            grand_vat_tax = 0
            grand_cancel_amt = 0
            refund_amt_sum = 0
            total_due_amt = 0
            grand_total_gross_dis = 0
            total_discount_sum = 0

            # Initialize collections
            total_collection = 0
            total_due_collection = 0
            total_refund_collection = 0
            total_cost_amt = 0

            for pay in payments:
                # Convert pay_amt to a float
                pay_amt = float(pay.pay_amt)
                # collection
                if pay.collection_mode == "1":
                    total_collection += pay_amt
                # due collection
                elif pay.collection_mode == "2":
                    total_due_collection += pay_amt
                # refund collection
                elif pay.collection_mode == "3":
                    total_refund_collection += pay_amt

            # Dictionary to store details by invoice ID
            inv_details = {}

            for invdtl in details:
                # Use the correct structure for inv_id
                inv_id = invdtl.inv_id.inv_id  # Assuming inv_id is a field in invdtl

                # Initialize list for each inv_id if not already present
                if inv_id not in inv_details:
                    inv_details[inv_id] = []

                # Append item details to the list under each inv_id
                inv_details[inv_id].append({
                    'item_id': invdtl.item_id.item_id if invdtl.item_id else '',
                    'item_name': (invdtl.item_id.item_name if invdtl.item_id else invdtl.item_name or '')
                                 + (' (Return)' if invdtl.is_return else ''),
                    'sales_rate': invdtl.sales_rate,
                    'qty': invdtl.qty,
                    'uom': invdtl.item_id.item_uom_id.item_uom_name if invdtl.item_id and invdtl.item_id.item_uom_id else '',
                })

            for buyer in cost_buyer:
                cost_amt = buyer.other_exps_amt
                total_cost_amt += cost_amt

            # Item rate over invoice items
            item_total = sum(detail.sales_rate * detail.qty for detail in details)
            total_sales += item_total

            # Discount calculation
            item_w_dis = sum(((detail.item_w_dis / detail.qty) * (detail.qty - detail.is_cancel_qty)) for detail in details if detail.qty)
            grand_total_dis += item_w_dis
            grand_total_dis = round(grand_total_dis, 2)

            total_gross_dis = sum(((detail.gross_dis / detail.qty) * (detail.qty - detail.is_cancel_qty)) for detail in details if detail.qty)
            grand_total_gross_dis += total_gross_dis
            grand_total_gross_dis = round(grand_total_gross_dis, 2)

            total_discount_sum = grand_total_dis + grand_total_gross_dis
            total_discount_sum = round(total_discount_sum, 2)

            # VAT tax calculation
            item_wise_total_vat_tax = sum(((detail.gross_vat_tax / detail.qty) * (detail.qty - detail.is_cancel_qty)) for detail in details if detail.qty)
            grand_vat_tax += item_wise_total_vat_tax
            grand_vat_tax = round(grand_vat_tax, 2)

            # Cancel amount calculation
            total_item_cancel_amt = sum(detail.sales_rate * detail.is_cancel_qty for detail in details)
            grand_cancel_amt += total_item_cancel_amt

            # Calculate total net bill for this invoice
            total_net_bill = ((total_sales + grand_vat_tax + total_cost_amt) - (total_discount_sum + grand_cancel_amt))
            total_net_bill = round(total_net_bill, 2)

            grand_collection = total_collection + total_due_collection
            # total collection amt + total due collection amt
            
            # total net collection
            total_net_collection = (grand_collection - total_refund_collection)
            # grand total net collection
            

            # total dues bill
            total_dues = total_net_bill - total_net_collection
            total_dues = round(total_dues, 0)

            if total_dues > 0 or total_dues < 0:
                # Append invoice-wise data to the combined_data list
                combined_data.append({
                    'invoice': invoice.inv_no or invoice.inv_id,
                    'inv_id': invoice.inv_id,
                    'invoice_date': invoice.invoice_date,
                    'customer_name': invoice.customer_name or '',
                    'gender': invoice.gender,
                    'mobile_number': invoice.mobile_number or '',
                    'customer_type': 'Register' if invoice.reg_id_id else 'Non Register',
                    'total_sales': total_sales,
                    'grand_total_dis': grand_total_dis,
                    'grand_vat_tax': grand_vat_tax,
                    'grand_cancel_amt': grand_cancel_amt,
                    'refund_amt_sum': refund_amt_sum,
                    'total_net_bill': total_net_bill,
                    'total_due_amt': total_due_amt,
                    'grand_total_gross_dis': grand_total_gross_dis,
                    'total_discount_sum': total_discount_sum,
                    'total_collection_amt': total_collection,
                    'total_due_collection_amt': total_due_collection,
                    'total_refund_collection_amt': total_refund_collection,
                    'total_cost_amt': total_cost_amt,
                    'grand_collection': grand_collection,
                    'total_net_collection': total_net_collection,
                    'total_dues': total_dues,
                    'inv_details': inv_details.get(invoice.inv_id, []),
                })

                # Update the all_grand totals
                all_total_sales += total_sales
                all_grand_vat_tax += grand_vat_tax
                all_grand_cancel_amt += grand_cancel_amt
                all_total_net_bill += total_net_bill
                all_total_net_bill = round(all_total_net_bill, 2)
                all_total_discount_sum += total_discount_sum
                grand_total_collection += total_collection
                grand_total_due_collection += total_due_collection
                total_grand_collection += grand_collection
                grand_total_refund_collection += total_refund_collection
                grand_total_net_collection += total_net_collection
                grand_total_net_collection = round(grand_total_net_collection, 2)
                grand_total_dues += total_dues
                grand_total_dues = round(grand_total_dues, 0)
                grand_total_cost_amt += total_cost_amt
                

        data = {
            'combined_data': combined_data,
            'all_total_sales': all_total_sales,
            'all_total_discount_sum': all_total_discount_sum,
            'all_grand_vat_tax': all_grand_vat_tax,
            'all_grand_cancel_amt': all_grand_cancel_amt,
            'all_total_net_bill': all_total_net_bill,
            'grand_total_collection': grand_total_collection,
            'total_grand_collection': total_grand_collection,
            'grand_total_due_collection': grand_total_due_collection,
            'total_refund_collection': total_refund_collection,
            'grand_total_refund_collection': grand_total_refund_collection,
            'grand_total_cost_amt': grand_total_cost_amt,
            'grand_total_net_collection': grand_total_net_collection,
            'grand_total_dues': grand_total_dues,
            'customer_type': customer_type,
            # org and branch info
            'start_from': start_from,
            'end_from': end_from,
            'org_name': organization.org_name if organization else '',
            'org_address': organization.address if organization else '',
            'org_email': organization.email if organization else '',
            'org_website': organization.website if organization else '',
            'org_hotline': organization.hotline if organization else '',
            'org_fax': organization.fax if organization else '',
            'branch_name': branch.branch_name if branch else '',
        }

        return JsonResponse(data)

    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)