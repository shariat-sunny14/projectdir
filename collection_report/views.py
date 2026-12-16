from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, F, Sum
from collections import defaultdict
from django.db.models import FloatField
from decimal import Decimal
from datetime import datetime
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from G_R_N_with_without.models import without_GRN, without_GRNdtl
from hrm.models import employeesalary
from item_pos.models import carrying_cost_payments, invoice_list, invoicedtl_list, payment_list, rent_others_exps, without_invoice_collection
from item_pos.exps_paymode import split_by_kind, mode_kind, mode_name, norm_mode
from loan_management.models import LoanTransaction, LoanType
from organizations.models import branchslist, organizationlst
from bank_statement.models import cash_on_hands, daily_bank_statement
from finance_accounts.posting import cash_deposit_q
from finance_accounts.cashdesk import home_transfer_total
from finance_accounts.cashpos import cash_position
from local_purchase.models import local_purchase, local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receive, manual_return_receivedtl
from clients_transection.models import paymentsdtls
from user_setup.models import access_list
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def collectionsReportManagerAPI(request):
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

    return render(request, 'sales_coll_report/collection_report.html', context)

@login_required()
def collectionsDetailsReportManagerAPI(request):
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

    return render(request, 'sales_coll_report/coll_dtls_report.html', context)

# ======================================================
# collections report api
# ======================================================
# ─────────────────────────────────────────────────────────
# Category → payment_mode/payment_method values mapping
# ─────────────────────────────────────────────────────────
CASH_MODES = [1]
BANK_MODES = [2, 3, 4, 9]
MOBILE_BANKING_MODES = [5, 6, 7, 8]


def _cdc_total(label, queryset, mode_field, amount_field, mode_values, d1, d2, org_id, branch_id, loan_type=None):
    """_category_total for salary / loan: an entry changed after its day was closed is counted as the closed day correction
    register says (the closed day keeps it as it was, the change is on the day it was made; finance_accounts/closedday.py)."""
    try:
        from finance_accounts.closedday import report_total
        return report_total(label, queryset, mode_field, amount_field, mode_values, d1, d2, org_id, branch_id, loan_type)
    except Exception as e:
        print('closed day correction (collection report) error:', e)
        return _category_total(queryset, mode_field, amount_field, mode_values)


def _category_total(queryset, mode_field, amount_field, mode_values):
    """
    Sums amount_field for rows where mode_field is in mode_values.
    Returns a plain float (0 if no matching rows).
    """
    total = queryset.filter(**{f"{mode_field}__in": mode_values}).aggregate(
        s=Sum(amount_field)
    )['s']
    return float(total or 0)

@login_required()
def collectionsReportAPI(request):
    
    start_from = None
    end_from = None

    # Define context here
    combined_data = []

    grand_total_net_collection = 0
    total_collection = 0
    total_due_collection = 0
    total_grand_collection = 0
    total_refund_collection = 0
    total_adjust_collection = 0
    grandtotal_sales = 0
    grand_total_discount = 0
    grand_total_vat_tax = 0
    grand_total_cancel_amt = 0
    grand_total_net_bill = 0
    total_other_exp_amt = 0
    other_exp_mb_amt = 0
    other_exp_b_amt = 0
    total_other_exp_all = 0
    grand_total_collection = 0
    grandtotal_cost = 0
    total_daily_deposit = 0
    deposit_main_branch = 0
    dep_rec_sub_branch = 0
    total_cash_on_hand = 0
    grand_mobile_bank_coll = 0
    grand_total_bank_coll = 0
    grand_total_amt = 0
    grand_ret_total_amt = 0
    grand_mrr_total_amt = 0
    grand_carrying_pay_amt = 0
    grand_bkash_coll_amt = 0
    grand_nagad_coll_amt = 0
    grand_upay_coll_amt = 0
    grand_ucash_coll_amt = 0
    mobile_bank_coll = 0
    net_mobile_bank_coll = 0
    grand_bkash_ref_amt = 0
    grand_nagad_ref_amt = 0
    grand_upay_ref_amt = 0
    grand_ucash_ref_amt = 0
    total_mobile_bank_refund = 0
    grand_mobile_bank = 0
    grand_cheque_coll_amt = 0
    grand_debit_card_coll_amt = 0
    grand_credit_card_coll_amt = 0
    grand_bank_deposit_coll_amt = 0
    total_bank_coll_amt = 0
    net_bank_coll_amt = 0
    grand_cheque_ref_amt = 0
    grand_debit_card_ref_amt = 0
    grand_credit_card_ref_amt = 0
    grand_bank_deposit_ref_amt = 0
    total_bank_refund_amt = 0
    grand_total_bank_coll = 0
    grand_woinvcoll_amt = 0
    grand_woinvcoll_mb_amt = 0
    grand_woinvcoll_b_amt = 0
    grand_regclipay_amt = 0
    grand_regclipay_mb_amt = 0
    grand_regclipay_b_amt = 0
    grand_suppclipay_amt = 0
    grand_suppclipay_mb_amt = 0
    grand_suppclipay_b_amt = 0
    net_collection_cash = 0
    net_sub_total_coll_cash = 0
    total_remaining_collection = 0
    # salary and loan transaction
    salary_cash = 0
    salary_bank = 0
    salary_mobile_banking = 0
    loan_cash = 0
    loan_bank = 0
    loan_mobile_banking = 0
    loan_repay_cash = 0
    loan_repay_bank = 0
    loan_repay_mobile_banking = 0

    if request.method == "POST":
        try:
            start_from = request.POST.get('start_from')
            end_from = request.POST.get('end_from')
            org_id = request.POST.get('org_id')
            branch_id = request.POST.get('branch_id')

            # Parse the dates from the request POST data
            start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
            end_from = datetime.strptime(end_from, '%Y-%m-%d').date()

            # Query data from your models
            payments = payment_list.objects.filter(pay_date__range=(start_from, end_from), inv_id__org_id=org_id, inv_id__branch_id=branch_id).all()
            # is_carrying_cost=False
            other_rent_exp = rent_others_exps.objects.filter(other_exps_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id, is_carrying_cost=False).all()
            carrying_cost_buyer = rent_others_exps.objects.filter(is_buyer=True, org_id=org_id, branch_id=branch_id, is_carrying_cost=True).all()
            invoice_details = invoicedtl_list.objects.filter(inv_id__org_id=org_id, inv_id__branch_id=branch_id).all()
            bank_deposits = daily_bank_statement.objects.filter(deposit_date__range=(start_from, end_from), is_bank_statement=True, org_id=org_id, branch_id=branch_id).filter(cash_deposit_q()).all()   # cash-method deposits only, same as Day Close
            daily_cash_on_hand = cash_on_hands.objects.in_range(org_id, branch_id, start_from, end_from)  # date-wise rows of the range; their SUM = range value
            local_purchases = local_purchase.objects.filter(transaction_date__range=(start_from, end_from), is_approved=True, is_cash=True, id_org=org_id, branch_id=branch_id)
            local_purchasedtls = local_purchasedtl.objects.filter(lp_rec_date__range=(start_from, end_from)).select_related('lp_id').all()
            lp_returndtls = lp_return_details.objects.filter(returned_date__range=(start_from, end_from)).select_related('lp_id').all()
            manual_return_rec = manual_return_receive.objects.filter(transaction_date__range=(start_from, end_from), is_approved=True, is_cash=True, id_org=org_id, branch_id=branch_id)
            manu_return_recdtls = manual_return_receivedtl.objects.filter(manu_ret_rec_date__range=(start_from, end_from)).select_related('manu_ret_rec_id').all()
            submit_main_branch = daily_bank_statement.objects.filter(deposit_date__range=(start_from, end_from), is_branch_deposit=True, org_id=org_id, branch_id=branch_id).all()
            deposit_rec_sub_branch = daily_bank_statement.objects.filter(deposit_date__range=(start_from, end_from), is_branch_deposit_receive=True, org_id=org_id, branch_id=branch_id).all()
            carrying_cost_payment = carrying_cost_payments.objects.filter(c_cost_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id).all()
            without_inv_coll = without_invoice_collection.objects.filter(coll_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id).all()
            # registration client
            reg_client_payment = paymentsdtls.objects.filter(pay_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id, is_reg_client=True).all()
            # supplier client
            supplier_client_payment = paymentsdtls.objects.filter(pay_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id, is_supplier_party=True).all()
            # Fetch the organization and branch details
            organization = organizationlst.objects.filter(org_id=org_id).first()
            branch = branchslist.objects.filter(branch_id=branch_id).first()
            
            # ─────────────────────────────────────────────
            # employeesalary — base filtered queryset
            # ─────────────────────────────────────────────
            salary_qs = employeesalary.objects.filter(
                payment_date__range=(start_from, end_from),
                org_id=org_id,
                payment_branch_id=branch_id,
                is_active=True,
            )

            salary_cash = _cdc_total('hrm.employeesalary', salary_qs, 'payment_mode', 'net_salary', CASH_MODES, start_from, end_from, org_id, branch_id)
            salary_bank = _cdc_total('hrm.employeesalary', salary_qs, 'payment_mode', 'net_salary', BANK_MODES, start_from, end_from, org_id, branch_id)
            salary_mobile_banking = _cdc_total('hrm.employeesalary', salary_qs, 'payment_mode', 'net_salary', MOBILE_BANKING_MODES, start_from, end_from, org_id, branch_id)

            # ─────────────────────────────────────────────
            # LoanTransaction — base filtered queryset
            #    (adjust loan_type filter as needed — currently only disbursements)
            # ─────────────────────────────────────────────
            loan_base_qs = LoanTransaction.objects.filter(
                transaction_date__range=(start_from, end_from),
                org_id=org_id,
                payment_branch_id=branch_id,
                is_active=True,
            )

            # ──) LOAN_DISBURSEMENT breakdown ──
            loan_disb_qs = loan_base_qs.filter(loan_type=LoanType.LOAN_DISBURSEMENT)

            loan_cash = _cdc_total('loan_management.loantransaction', loan_disb_qs, 'payment_method', 'amount', CASH_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_DISBURSEMENT)
            loan_bank = _cdc_total('loan_management.loantransaction', loan_disb_qs, 'payment_method', 'amount', BANK_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_DISBURSEMENT)
            loan_mobile_banking = _cdc_total('loan_management.loantransaction', loan_disb_qs, 'payment_method', 'amount', MOBILE_BANKING_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_DISBURSEMENT)

            # ──) LOAN_REPAYMENT breakdown ──
            loan_repay_qs = loan_base_qs.filter(loan_type=LoanType.LOAN_REPAYMENT)

            loan_repay_cash = _cdc_total('loan_management.loantransaction', loan_repay_qs, 'payment_method', 'amount', CASH_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_REPAYMENT)
            loan_repay_bank = _cdc_total('loan_management.loantransaction', loan_repay_qs, 'payment_method', 'amount', BANK_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_REPAYMENT)
            loan_repay_mobile_banking = _cdc_total('loan_management.loantransaction', loan_repay_qs, 'payment_method', 'amount', MOBILE_BANKING_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_REPAYMENT)

    
            # ─────────────────────────────────────────────
            # employeesalary and LoanTransaction end
            # ─────────────────────────────────────────────
                        
            # carrying cost payments
            for carrying_pay in carrying_cost_payment:
                carrying_pay_amt = carrying_pay.c_cost_amt
                grand_carrying_pay_amt += carrying_pay_amt
                grand_carrying_pay_amt = round(grand_carrying_pay_amt, 2)
            
            # without invoice collection amt
            for woinvcoll in without_inv_coll:
                woinvcoll_paymode = str(woinvcoll.collection_mode)  # Ensure string comparison
                woinvcoll_amt = woinvcoll.collection_amt or 0  # Handle None values

                if woinvcoll_paymode == '1':  # String comparison
                    grand_woinvcoll_amt += woinvcoll_amt
                    grand_woinvcoll_amt = round(grand_woinvcoll_amt, 2)

                elif woinvcoll_paymode in ['5', '6', '7', '8']:  # String comparison
                    grand_woinvcoll_mb_amt += woinvcoll_amt
                    grand_woinvcoll_mb_amt = round(grand_woinvcoll_mb_amt, 2)

                elif woinvcoll_paymode in ['2', '3', '4', '9']:  # String comparison
                    grand_woinvcoll_b_amt += woinvcoll_amt
                    grand_woinvcoll_b_amt = round(grand_woinvcoll_b_amt, 2)
            
            # registration client payment amt
            for regclipay in reg_client_payment:
                regclipay_paymode = str(regclipay.pay_mode)  # Ensure string comparison
                regclipay_amt = regclipay.pay_amount or 0  # Handle None values

                if regclipay_paymode == '1':  # String comparison
                    grand_regclipay_amt += regclipay_amt
                    grand_regclipay_amt = round(grand_regclipay_amt, 2)

                elif regclipay_paymode in ['5', '6', '7', '8']:  # String comparison
                    grand_regclipay_mb_amt += regclipay_amt
                    grand_regclipay_mb_amt = round(grand_regclipay_mb_amt, 2)

                elif regclipay_paymode in ['2', '3', '4', '9']:  # String comparison
                    grand_regclipay_b_amt += regclipay_amt
                    grand_regclipay_b_amt = round(grand_regclipay_b_amt, 2)
            
            # Supplier client payment amt
            for suppclipay in supplier_client_payment:
                suppclipay_paymode = str(suppclipay.pay_mode)  # Ensure string comparison
                suppclipay_amt = suppclipay.pay_amount or 0  # Handle None values

                if suppclipay_paymode == '1':  # String comparison
                    grand_suppclipay_amt += suppclipay_amt
                    grand_suppclipay_amt = round(grand_suppclipay_amt, 2)

                elif suppclipay_paymode in ['5', '6', '7', '8']:  # String comparison
                    grand_suppclipay_mb_amt += suppclipay_amt
                    grand_suppclipay_mb_amt = round(grand_suppclipay_mb_amt, 2)

                elif suppclipay_paymode in ['2', '3', '4', '9']:  # String comparison
                    grand_suppclipay_b_amt += suppclipay_amt
                    grand_suppclipay_b_amt = round(grand_suppclipay_b_amt, 2)

            # manual return receive 
            for mret_rec in manual_return_rec:
                # Filter manu return recdtls
                manu_ret_rec_details = manu_return_recdtls.filter(manu_ret_rec_id=mret_rec)

                for manurrdtl in manu_ret_rec_details:
                    # Extract relevant attributes
                    mrr_qty = manurrdtl.manu_ret_rec_qty or 0  # Default to 0 if None
                    mrr_price = manurrdtl.unit_price or 0
                    mrr_discount = manurrdtl.dis_percentage or 0

                    # Calculate total amount, discount, and final amount
                    mrr_totalamt = mrr_qty * mrr_price
                    total_mrr_dis_per = mrr_discount / 100
                    total_mrr_dis_amt = mrr_totalamt * total_mrr_dis_per

                    # Accumulate the final amount
                    grand_mrr_total_amt += mrr_totalamt - total_mrr_dis_amt

            for lpdata in local_purchases:
                # Filter purchase details and return details by local purchase ID
                lp_details = local_purchasedtls.filter(lp_id=lpdata)
                lp_return_dtls = lp_returndtls.filter(lp_id=lpdata)

                for detail in lp_details:
                    # Extract relevant attributes
                    lp_qty = detail.lp_rec_qty or 0  # Default to 0 if None
                    lp_price = detail.unit_price or 0
                    lp_discount = detail.dis_percentage or 0

                    # Calculate total amount, discount, and final amount
                    lp_totalamt = lp_qty * lp_price
                    total_lp_dis_per = lp_discount / 100
                    total_dis_amt = lp_totalamt * total_lp_dis_per

                    # Accumulate the final amount
                    grand_total_amt += lp_totalamt - total_dis_amt

                for returndtls in lp_return_dtls:
                    # Fetch the relevant `local_purchasedtl` record for the returned item
                    related_detail = local_purchasedtl.objects.filter(lp_id=returndtls.lp_id, item_id=returndtls.item_id).first()

                    if related_detail:
                        # Extract attributes from the related detail instance
                        lp_ret_qty = returndtls.lp_return_qty or 0
                        lp_ret_can_qty = returndtls.is_cancel_qty or 0
                        lp_ret_price = related_detail.unit_price or 0
                        lp_ret_discount = related_detail.dis_percentage or 0

                        # Calculate total amount, discount, and final amount for return
                        lp_ret_totalamt = (lp_ret_qty - lp_ret_can_qty) * lp_ret_price
                        total_lpret_dis_per = lp_ret_discount / 100
                        total_ret_dis_amt = lp_ret_totalamt * total_lpret_dis_per

                        # Accumulate the return amount
                        grand_ret_total_amt += lp_ret_totalamt - total_ret_dis_amt

            # Sum the diposit rec from sub branch over the date range
            dep_rec_sub_branch = deposit_rec_sub_branch.aggregate(
                total_amount=Sum('deposits_amt')
            )['total_amount'] or 0  # Return 0 if no deposits are found

            # Sum the diposit of the main branch over the date range
            deposit_main_branch = submit_main_branch.aggregate(
                total_amount=Sum('deposits_amt')
            )['total_amount'] or 0  # Return 0 if no deposits are found

            # Sum the deposits_amt over the date range
            total_daily_deposit = bank_deposits.aggregate(
                total_amount=Sum('deposits_amt')
            )['total_amount'] or 0  # Return 0 if no deposits are found

            # Calculate total cash on hand
            total_cash_on_hand = round(sum(float(hands.on_hand_cash or 0) for hands in daily_cash_on_hand), 2)

            # Calculate carrying cost from buyer per inv_id
            buyer_total_cost = carrying_cost_buyer.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                total_cost=Sum(F('other_exps_amt'), output_field=FloatField())
            )

            # Initialize empty dictionary to group inv_details by inv_id
            inv_details = {}

            # Check if invoice_details exist
            if invoice_details.exists():
                
                for invItem in invoice_details.filter(inv_id__in=payments.values_list('inv_id', flat=True)):
                    inv_id = invItem.inv_id.inv_id

                    # Initialize list for each inv_id if not already present
                    if inv_id not in inv_details:
                        inv_details[inv_id] = []

                    # Append item details to the list under each inv_id
                    inv_details[inv_id].append({
                        'item_id': invItem.item_id.item_id,
                        'item_name': invItem.item_id.item_name,
                        'sales_rate': invItem.sales_rate,
                        'qty': invItem.qty,
                        'uom': invItem.item_id.item_uom_id.item_uom_name,
                    })

                # Calculate total sales per inv_id
                sales_totals = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    total_sales=Sum(F('sales_rate') * F('qty'), output_field=FloatField())
                )

                item_w_discount = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    item_disc=Sum(((F('item_w_dis') / F('qty')) * ((F('qty') - F('is_cancel_qty')))), output_field=FloatField())
                )

                gross_discount = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    gross_disc=Sum(((F('gross_dis') / F('qty')) * ((F('qty') - F('is_cancel_qty')))), output_field=FloatField())
                )

                item_w_gross_vat_tax = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    total_vat_tax=Sum(((F('gross_vat_tax') / F('qty')) * ((F('qty') - F('is_cancel_qty')))), output_field=FloatField())
                )

                cancel_amt = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    total_cancel_amt=Sum((F('sales_rate') * F('is_cancel_qty')), output_field=FloatField())
                )
            else:
                # Set all totals to 0.0 if no invoice details are found
                sales_totals = [{'total_sales': 0}]
                item_w_discount = [{'item_disc': 0}]
                gross_discount = [{'gross_disc': 0}]
                item_w_gross_vat_tax = [{'total_vat_tax': 0}]
                cancel_amt = [{'total_cancel_amt': 0}]

            # Create a dictionary to store collections for each inv_id
            collections_by_inv_id = defaultdict(lambda: {
                'total_collection_amt': 0.0,
                'total_due_collection_amt': 0.0,
                'total_refund_collection_amt': 0.0,
                'total_adjust_amt': 0.0,
                'total_sales': 0.0,
                'total_cost': 0.0,
                'item_disc': 0.0,
                'gross_disc': 0.0,
                'total_vat_tax': 0.0,
                'total_cancel_amt': 0.0,
                'total_net_bill': 0.0,
                'total_bkash_coll_amt': 0.0,
                'total_nagad_coll_amt': 0.0,
                'total_upay_coll_amt': 0.0,
                'total_ucash_coll_amt': 0.0,
                'total_bkash_refund_amt': 0.0,
                'total_nagad_refund_amt': 0.0,
                'total_upay_refund_amt': 0.0,
                'total_ucash_refund_amt': 0.0,
                'total_check_coll_amt': 0.0,
                'total_debit_coll_amt': 0.0,
                'total_credit_coll_amt': 0.0,
                'bank_deposit_coll_amt': 0.0,
                'total_check_refund_amt': 0.0,
                'total_debit_refund_amt': 0.0,
                'total_credit_refund_amt': 0.0,
                'bank_deposit_refund_amt': 0.0,
                'bkash_coll_amt': 0.0,
                'nagad_coll_amt': 0.0,
                'upay_coll_amt': 0.0,
                'ucash_coll_amt': 0.0,
                'bkash_ref_amt': 0.0,
                'nagad_ref_amt': 0.0,
                'upay_ref_amt': 0.0,
                'ucash_ref_amt': 0.0,
                'cheque_coll_amt': 0.0,
                'debit_card_coll_amt': 0.0,
                'credit_card_coll_amt': 0.0,
                'bank_deposit_coll_amt': 0.0,
                'cheque_ref_amt': 0.0,
                'debit_card_ref_amt': 0.0,
                'credit_card_ref_amt': 0.0,
                'bank_deposit_ref_amt': 0.0,
                'total_collection_amt_cash': 0.0,
                'total_due_collection_amt_cash': 0.0,
                'total_refund_collection_amt_cash': 0.0,
                'coll_pay_modes': [],
                'ref_pay_modes': [],
            })

            # other rent or expence
            # Pay Mode wise (item_pos/exps_paymode.py): Cash -> cash section, Bkash/Nagad/Upay/UCash -> Mobile Bank,
            # Bank Deposit/Cheque/Card -> Bank. Old rows (before Pay Mode) are all Cash.
            _oe_cash, other_exp_mb_amt, other_exp_b_amt = split_by_kind(other_rent_exp)
            total_other_exp_amt += _oe_cash
            total_other_exp_all = round(_oe_cash + other_exp_mb_amt + other_exp_b_amt, 2)

            # Define a Mobile Banking mapping of pay_mode to collection keys
            pay_mode_mobile_bank_key = {
                "5": 'total_bkash_coll_amt',
                "6": 'total_nagad_coll_amt',
                "7": 'total_upay_coll_amt',
                "8": 'total_ucash_coll_amt',
            }

            pay_mode_mobile_bank_key_refund = {
                "5": 'total_bkash_refund_amt',
                "6": 'total_nagad_refund_amt',
                "7": 'total_upay_refund_amt',
                "8": 'total_ucash_refund_amt',
            }

            # Define a Bank mapping of pay_mode to collection keys
            pay_mode_bank_key = {
                "2": 'total_check_coll_amt',
                "3": 'total_debit_coll_amt',
                "4": 'total_credit_coll_amt',
                "9": 'bank_deposit_coll_amt',
            }

            pay_mode_bank_key_refund = {
                "2": 'total_check_refund_amt',
                "3": 'total_debit_refund_amt',
                "4": 'total_credit_refund_amt',
                "9": 'bank_deposit_refund_amt',
            }

            for paymentData in payments:
                # Ensure pay_mode is a string for safe comparison
                pay_mode = str(paymentData.pay_mode).strip()

                # Ensure collection_mode is a string
                collection_mode = str(paymentData.collection_mode).strip()

                inv_id = paymentData.inv_id

                # Convert pay_amt to a float
                pay_amt = float(paymentData.pay_amt or 0.0)

                # pay_modes gets
                if paymentData.collection_mode in ('1','2'):
                    collections_by_inv_id[inv_id]['coll_pay_modes'].append(pay_mode)
                elif paymentData.collection_mode == "3":
                    collections_by_inv_id[inv_id]['ref_pay_modes'].append(pay_mode)
                
                # collection
                if collection_mode == "1":
                    collections_by_inv_id[inv_id]['total_collection_amt'] += pay_amt
                # due collection
                elif collection_mode == "2":
                    collections_by_inv_id[inv_id]['total_due_collection_amt'] += pay_amt

                # Refund
                elif collection_mode == "3":
                    collections_by_inv_id[inv_id]['total_refund_collection_amt'] += pay_amt
                
                # Adjust collection
                elif collection_mode == "4":
                    collections_by_inv_id[inv_id]['total_adjust_amt'] += pay_amt

                # ================= paymode "1" wise cash pay amt =================
                # cash collection
                if collection_mode == "1" and pay_mode == "1":
                    collections_by_inv_id[inv_id]['total_collection_amt_cash'] += pay_amt
                # cash due collection
                elif collection_mode == "2" and pay_mode == "1":
                    collections_by_inv_id[inv_id]['total_due_collection_amt_cash'] += pay_amt

                # cash Refund
                elif collection_mode == "3" and pay_mode == "1":
                    collections_by_inv_id[inv_id]['total_refund_collection_amt_cash'] += pay_amt
                # ================= paymode "1" wise cash pay amt =================

                # =========================== mobile bank wise collections =====================
                # mobile bank wise collections
                mobile_bank_key = pay_mode_mobile_bank_key.get(pay_mode)
                if mobile_bank_key:
                    if collection_mode in ('1','2'):
                        collections_by_inv_id[inv_id][mobile_bank_key] += pay_amt

                # =========================== mobile bank wise collections Refund=====================
                # mobile bank wise collections Refund
                mobile_bank_key_refund = pay_mode_mobile_bank_key_refund.get(pay_mode)
                if mobile_bank_key_refund:
                    if collection_mode == "3":
                        collections_by_inv_id[inv_id][mobile_bank_key_refund] += pay_amt


                # =========================== bank wise collections =====================
                # bank wise collections
                bank_key = pay_mode_bank_key.get(pay_mode)
                if bank_key:
                    if collection_mode in ('1','2'):
                        collections_by_inv_id[inv_id][bank_key] += pay_amt

                # =========================== bank wise collections Refund =====================
                # bank wise collections Refund
                bank_key_refund = pay_mode_bank_key_refund.get(pay_mode)
                if bank_key_refund:
                    if collection_mode == "3":
                        collections_by_inv_id[inv_id][bank_key_refund] += pay_amt

            for inv_id, collections in collections_by_inv_id.items():
                # Get total sales for this inv_id from the annotated values
                try:
                    sales_total_entry = sales_totals.get(inv_id=inv_id)
                    total_sales = sales_total_entry['total_sales'] if sales_total_entry else 0
                    collections['total_sales'] = total_sales
                    grandtotal_sales += total_sales
                except ObjectDoesNotExist:
                    total_sales = 0
                    collections['total_sales'] = total_sales
                    grandtotal_sales += total_sales

                try:
                    cost_entry = buyer_total_cost.get(inv_id=inv_id)
                    total_cost = cost_entry['total_cost'] if cost_entry else 0
                    collections['total_cost'] = total_cost
                    grandtotal_cost += total_cost
                except ObjectDoesNotExist:
                    total_cost = 0
                    collections['total_cost'] = total_cost
                    grandtotal_cost += total_cost
                
                # item wise discount
                try:
                    item_disc = item_w_discount.get(inv_id=inv_id)['item_disc'] if item_w_discount else 0
                    collections['item_disc'] = item_disc
                    item_disc = round(item_disc, 2)
                except ObjectDoesNotExist:
                    item_disc = 0
                    collections['item_disc'] = item_disc
                    item_disc = round(item_disc, 2)

                # gross discount
                try:
                    gross_disc = gross_discount.get(inv_id=inv_id)['gross_disc'] if gross_discount else 0
                    collections['gross_disc'] = gross_disc
                    gross_disc = round(gross_disc, 2)
                except ObjectDoesNotExist:
                    gross_disc = 0
                    collections['gross_disc'] = gross_disc
                    gross_disc = round(gross_disc, 2)

                # total discount
                total_discount = collections['item_disc'] + collections['gross_disc']
                total_discount = round(total_discount, 2)
                # total discount sun
                grand_total_discount += total_discount
                grand_total_discount = round(grand_total_discount, 2)

                # total vat tax
                try:
                    total_vat_tax = item_w_gross_vat_tax.get(inv_id=inv_id)['total_vat_tax'] if item_w_gross_vat_tax else 0
                    collections['total_vat_tax'] = total_vat_tax
                    total_vat_tax = round(total_vat_tax, 2)
                    # grand total vat tax
                    grand_total_vat_tax += total_vat_tax
                    grand_total_vat_tax = round(grand_total_vat_tax, 2)
                except ObjectDoesNotExist:
                    total_vat_tax = 0
                    collections['total_vat_tax'] = total_vat_tax
                    total_vat_tax = round(total_vat_tax, 2)
                    # grand total vat tax
                    grand_total_vat_tax += total_vat_tax
                    grand_total_vat_tax = round(grand_total_vat_tax, 2)

                # total cancel amount
                try:
                    total_cancel_amt = cancel_amt.get(inv_id=inv_id)['total_cancel_amt'] if cancel_amt else 0
                    collections['total_cancel_amt'] = total_cancel_amt
                    total_cancel_amt = round(total_cancel_amt, 2)
                    # grand total cancel amount
                    grand_total_cancel_amt += total_cancel_amt
                    grand_total_cancel_amt = round(grand_total_cancel_amt, 2)
                except ObjectDoesNotExist:
                    total_cancel_amt = 0
                    collections['total_cancel_amt'] = total_cancel_amt
                    total_cancel_amt = round(total_cancel_amt, 2)
                    # grand total cancel amount
                    grand_total_cancel_amt += total_cancel_amt
                    grand_total_cancel_amt = round(grand_total_cancel_amt, 2)

                # total net bill
                total_net_bill = ((collections['total_sales'] + collections['total_vat_tax'] + collections['total_cost']) - (collections['item_disc'] + collections['gross_disc']) - collections['total_cancel_amt'])
                total_net_bill = round(total_net_bill, 2)
                # grand total_net_bill
                grand_total_net_bill += total_net_bill
                grand_total_net_bill = round(grand_total_net_bill, 2)

                ################# mobile bank collection #######################
                # bkash coll amt
                bkash_coll_amt = collections['total_bkash_coll_amt']
                grand_bkash_coll_amt += bkash_coll_amt
                grand_bkash_coll_amt = round(grand_bkash_coll_amt, 2)
                # nagad coll amt
                nagad_coll_amt = collections['total_nagad_coll_amt']
                grand_nagad_coll_amt += nagad_coll_amt
                grand_nagad_coll_amt = round(grand_nagad_coll_amt, 2)
                # upay coll amt
                upay_coll_amt = collections['total_upay_coll_amt']
                grand_upay_coll_amt += upay_coll_amt
                grand_upay_coll_amt = round(grand_upay_coll_amt, 2)
                # ucash coll amt
                ucash_coll_amt = collections['total_ucash_coll_amt']
                grand_ucash_coll_amt += ucash_coll_amt
                grand_ucash_coll_amt = round(grand_ucash_coll_amt, 2)

                ################# mobile bank Refund #######################
                # bkash Refund amt
                bkash_ref_amt = collections['total_bkash_refund_amt']
                grand_bkash_ref_amt += bkash_ref_amt
                grand_bkash_ref_amt = round(grand_bkash_ref_amt, 2)
                # nagad Refund amt
                nagad_ref_amt = collections['total_nagad_refund_amt']
                grand_nagad_ref_amt += nagad_ref_amt
                grand_nagad_ref_amt = round(grand_nagad_ref_amt, 2)
                # upay Refund amt
                upay_ref_amt = collections['total_upay_refund_amt']
                grand_upay_ref_amt += upay_ref_amt
                grand_upay_ref_amt = round(grand_upay_ref_amt, 2)
                # ucash Refund amt
                ucash_ref_amt = collections['total_ucash_refund_amt']
                grand_ucash_ref_amt += ucash_ref_amt
                grand_ucash_ref_amt = round(grand_ucash_ref_amt, 2)

                ################# bank collection #######################
                # Cheque coll amt
                cheque_coll_amt = collections['total_check_coll_amt']
                grand_cheque_coll_amt += cheque_coll_amt
                grand_cheque_coll_amt = round(grand_cheque_coll_amt, 2)
                # Debit Card coll amt
                debit_card_coll_amt = collections['total_debit_coll_amt']
                grand_debit_card_coll_amt += debit_card_coll_amt
                grand_debit_card_coll_amt = round(grand_debit_card_coll_amt, 2)
                # Credit Card coll amt
                credit_card_coll_amt = collections['total_credit_coll_amt']
                grand_credit_card_coll_amt += credit_card_coll_amt
                grand_credit_card_coll_amt = round(grand_credit_card_coll_amt, 2)
                # Bank Deposit coll amt
                bank_deposit_coll_amt = collections['bank_deposit_coll_amt']
                grand_bank_deposit_coll_amt += bank_deposit_coll_amt
                grand_bank_deposit_coll_amt = round(grand_bank_deposit_coll_amt, 2)

                ################# bank Refund #######################
                # Cheque Refund amt
                cheque_ref_amt = collections['total_check_refund_amt']
                grand_cheque_ref_amt += cheque_ref_amt
                grand_cheque_ref_amt = round(grand_cheque_ref_amt, 2)
                # Debit Card Refund amt
                debit_card_ref_amt = collections['total_debit_refund_amt']
                grand_debit_card_ref_amt += debit_card_ref_amt
                grand_debit_card_ref_amt = round(grand_debit_card_ref_amt, 2)
                # Credit Card Refund amt
                credit_card_ref_amt = collections['total_credit_refund_amt']
                grand_credit_card_ref_amt += credit_card_ref_amt
                grand_credit_card_ref_amt = round(grand_credit_card_ref_amt, 2)
                # Bank Deposit Refund amt
                bank_deposit_ref_amt = collections['bank_deposit_refund_amt']
                grand_bank_deposit_ref_amt += bank_deposit_ref_amt
                grand_bank_deposit_ref_amt = round(grand_bank_deposit_ref_amt, 2)

                ########################################
                grand_collection = collections['total_collection_amt'] + collections['total_due_collection_amt']
                grand_collection = round(grand_collection, 2)
                # total net collection
                total_net_collection = ((collections['total_collection_amt'] + collections['total_due_collection_amt']) - (collections['total_refund_collection_amt']))
                total_net_collection = round(total_net_collection, 2)

                # total collection amt
                collection = collections['total_collection_amt']
                collection = round(collection, 2)
                total_collection += collection
                total_collection = round(total_collection, 2)

                # total due collection amt
                due_collection = collections['total_due_collection_amt']
                due_collection = round(due_collection, 2)
                total_due_collection += due_collection
                total_due_collection = round(total_due_collection, 2)

                # total collection amt + total due collection amt
                total_grand_collection += grand_collection
                total_grand_collection = round(total_grand_collection, 2)

                # total refund collection
                refund_collection = collections['total_refund_collection_amt']
                refund_collection = round(refund_collection, 2)
                total_refund_collection += refund_collection
                total_refund_collection = round(total_refund_collection, 2)


                # total Adjust collection
                adjust_collection = collections['total_adjust_amt']
                adjust_collection = round(adjust_collection, 2)
                total_adjust_collection += adjust_collection
                total_adjust_collection = round(total_adjust_collection, 2)

                # grand total net collection
                grand_total_net_collection += total_net_collection
                grand_total_net_collection = round(grand_total_net_collection, 2)

                # ================== Actual net cash collections ================
                net_collection_cash = ((collections['total_collection_amt_cash'] + collections['total_due_collection_amt_cash']) - (collections['total_refund_collection_amt_cash']))
                net_collection_cash = round(net_collection_cash, 2)

                # grand total net collection cash
                net_sub_total_coll_cash += net_collection_cash
                net_sub_total_coll_cash = round(net_sub_total_coll_cash, 2)
                # ================== Actual net cash collections ================

                combined_data.append({
                    'inv_id': inv_id.inv_id,  # Assuming inv_id is the primary key
                    'inv_no': inv_id.inv_no or str(inv_id.inv_id),
                    'invoice_date': inv_id.invoice_date.strftime('%Y-%m-%d'),
                    'customer_name': inv_id.customer_name,
                    'address': inv_id.address,
                    'mobile_number': inv_id.mobile_number,
                    'coll_pay_modes': collections['coll_pay_modes'],
                    'ref_pay_modes': collections['ref_pay_modes'],
                    # Include other relevant fields similarly
                    'total_sales': total_sales,
                    'total_cost': total_cost,
                    'total_discount': total_discount,
                    'total_vat_tax': total_vat_tax,
                    'total_cancel_amt': total_cancel_amt,
                    'total_net_bill': total_net_bill,
                    'total_collection_amt': collections['total_collection_amt'],
                    'total_due_collection_amt': collections['total_due_collection_amt'],
                    'total_refund_collection_amt': collections['total_refund_collection_amt'],
                    'total_adjust_amt': collections['total_adjust_amt'],
                    'grand_collection': grand_collection,
                    'total_net_collection': total_net_collection,
                    'inv_details': inv_details.get(inv_id.inv_id, []),  # Grouped inv_details for each inv_id
                })
            
            # mobile bank collection
            mobile_bank_coll = grand_bkash_coll_amt + grand_nagad_coll_amt + grand_upay_coll_amt + grand_ucash_coll_amt
            net_mobile_bank_coll = ((mobile_bank_coll + grand_woinvcoll_mb_amt + loan_repay_mobile_banking) - (grand_regclipay_mb_amt + grand_suppclipay_mb_amt + other_exp_mb_amt + salary_mobile_banking + loan_mobile_banking))

            # mobile bank refund and grand collection
            total_mobile_bank_refund = grand_bkash_ref_amt + grand_nagad_ref_amt + grand_upay_ref_amt + grand_ucash_ref_amt
            grand_mobile_bank = net_mobile_bank_coll - total_mobile_bank_refund
            grand_mobile_bank_coll = round(grand_mobile_bank, 2)

            # bank collection
            total_bank_coll_amt = grand_cheque_coll_amt + grand_debit_card_coll_amt + grand_credit_card_coll_amt + grand_bank_deposit_coll_amt
            net_bank_coll_amt = ((total_bank_coll_amt + grand_woinvcoll_b_amt + loan_repay_bank) - (grand_regclipay_b_amt + grand_suppclipay_b_amt + other_exp_b_amt + salary_bank + loan_bank))
            
            # bank refund and grand collection 
            total_bank_refund_amt = grand_cheque_ref_amt + grand_debit_card_ref_amt + grand_credit_card_ref_amt + grand_bank_deposit_ref_amt
            grand_bank_coll = net_bank_coll_amt - total_bank_refund_amt
            grand_total_bank_coll = round(grand_bank_coll, 2)

            # grand total calculations
            grand_total_collection = ((net_sub_total_coll_cash + grand_ret_total_amt + dep_rec_sub_branch + grand_woinvcoll_amt + loan_repay_cash) - (total_other_exp_amt + grand_carrying_pay_amt + grand_total_amt + grand_mrr_total_amt + grand_regclipay_amt + grand_suppclipay_amt + salary_cash + loan_cash))
            grand_total_collection = round(grand_total_collection, 2)

            # Remaining Collection from Total Net Collection
            # Cash Transfer (Shop to Home) leaves the drawer like a deposit (not a bank deposit)
            home_transfer = home_transfer_total(org_id, branch_id, start_from, end_from)
            total_remaining_collection = (grand_total_collection - (deposit_main_branch + total_daily_deposit + home_transfer))
            total_remaining_collection = round(total_remaining_collection, 2)
            # Branch-wise daily cash: opening = previous day's counted closing + extra opening cash; cash on hand = opening + remaining
            _cp = cash_position(org_id, branch_id, start_from, end_from, total_remaining_collection)
            total_cash_on_hand = _cp['total_cash_on_hand']

            # entries behind each line, only to show them when a line is clicked (collection_report/row_details.py); no figure changes
            try:
                from .row_details import build as _row_details
                row_details = _row_details(collections_by_inv_id, without_inv_coll, reg_client_payment, supplier_client_payment, other_rent_exp,
                                           carrying_cost_payment, salary_qs, loan_disb_qs, loan_repay_qs, local_purchases, local_purchasedtls,
                                           lp_returndtls, manual_return_rec, manu_return_recdtls, bank_deposits, submit_main_branch, deposit_rec_sub_branch)
            except Exception as e:
                print('collections report row details error:', e)
                row_details = {}

            data = {
                'row_details': row_details,
                'combined_data': combined_data,
                'total_collection': total_collection,
                'total_due_collection': total_due_collection,
                'total_grand_collection': total_grand_collection,
                'total_refund_collection': total_refund_collection,
                'total_adjust_collection': total_adjust_collection,
                'grand_total_net_collection': grand_total_net_collection,
                'grandtotal_sales': grandtotal_sales,
                'grand_total_discount': grand_total_discount,
                'grand_total_vat_tax': grand_total_vat_tax,
                'grand_total_cancel_amt': grand_total_cancel_amt,
                'grand_total_net_bill': grand_total_net_bill,
                'total_other_exp_amt': total_other_exp_amt,
                'other_exp_mb_amt': other_exp_mb_amt,
                'other_exp_b_amt': other_exp_b_amt,
                'total_other_exp_all': total_other_exp_all,
                'grand_carrying_pay_amt': grand_carrying_pay_amt,
                'grand_total_collection': grand_total_collection,
                'total_remaining_collection': total_remaining_collection,
                'grandtotal_cost': grandtotal_cost,
                'total_daily_deposit': total_daily_deposit,
                'deposit_main_branch': deposit_main_branch,
                'home_transfer': home_transfer,
                'dep_rec_sub_branch': dep_rec_sub_branch,
                'total_cash_on_hand': total_cash_on_hand,
                **_cp,
                'grand_total_amt': grand_total_amt,
                'grand_ret_total_amt': grand_ret_total_amt,
                'grand_mrr_total_amt': grand_mrr_total_amt,
                'grand_bkash_coll_amt': grand_bkash_coll_amt,
                'grand_nagad_coll_amt': grand_nagad_coll_amt,
                'grand_upay_coll_amt': grand_upay_coll_amt,
                'grand_ucash_coll_amt': grand_ucash_coll_amt,
                'mobile_bank_coll': mobile_bank_coll,
                'net_mobile_bank_coll': net_mobile_bank_coll,
                'grand_bkash_ref_amt': grand_bkash_ref_amt,
                'grand_nagad_ref_amt': grand_nagad_ref_amt,
                'grand_upay_ref_amt': grand_upay_ref_amt,
                'grand_ucash_ref_amt': grand_ucash_ref_amt,
                'total_mobile_bank_refund': total_mobile_bank_refund,
                'grand_mobile_bank_coll': grand_mobile_bank_coll,
                'grand_cheque_coll_amt': grand_cheque_coll_amt,
                'grand_debit_card_coll_amt': grand_debit_card_coll_amt,
                'grand_credit_card_coll_amt': grand_credit_card_coll_amt,
                'grand_bank_deposit_coll_amt': grand_bank_deposit_coll_amt,
                'total_bank_coll_amt': total_bank_coll_amt,
                'net_bank_coll_amt': net_bank_coll_amt,
                'grand_cheque_ref_amt': grand_cheque_ref_amt,
                'grand_debit_card_ref_amt': grand_debit_card_ref_amt,
                'grand_credit_card_ref_amt': grand_credit_card_ref_amt,
                'grand_bank_deposit_ref_amt': grand_bank_deposit_ref_amt,
                'total_bank_refund_amt': total_bank_refund_amt,
                'grand_total_bank_coll': grand_total_bank_coll,
                'grand_total_bank_coll': grand_total_bank_coll,
                'grand_woinvcoll_amt': grand_woinvcoll_amt,
                'grand_woinvcoll_mb_amt': grand_woinvcoll_mb_amt,
                'grand_woinvcoll_b_amt': grand_woinvcoll_b_amt,
                'grand_regclipay_amt': grand_regclipay_amt,
                'grand_regclipay_mb_amt': grand_regclipay_mb_amt,
                'grand_regclipay_b_amt': grand_regclipay_b_amt,
                'grand_suppclipay_amt': grand_suppclipay_amt,
                'grand_suppclipay_mb_amt': grand_suppclipay_mb_amt,
                'grand_suppclipay_b_amt': grand_suppclipay_b_amt,
                'net_sub_total_coll_cash': net_sub_total_coll_cash,
                # salary and loan deduction
                'salary_cash': salary_cash,
                'salary_bank': salary_bank,
                'salary_mobile_banking': salary_mobile_banking,
                'loan_cash': loan_cash,
                'loan_bank': loan_bank,
                'loan_mobile_banking': loan_mobile_banking,
                'loan_repay_cash': loan_repay_cash,
                'loan_repay_bank': loan_repay_bank,
                'loan_repay_mobile_banking': loan_repay_mobile_banking,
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
        
        except Exception as e:
            # Log the exception
            print("An error occurred:", e)
            return JsonResponse({'error': str(e)}, status=500)
            # return JsonResponse({'error': 'An error occurred while processing the request'}, status=500)
    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)


#========================================sales due collection report ========================================
@login_required()
def salesDueCollectionReportAPI(request):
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

    return render(request, 'sales_coll_report/sales_due_coll_report.html', context)


@login_required()
def salesDueCollDetailsReportManagerAPI(request):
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

    return render(request, 'sales_coll_report/sales_due_coll_dtls_report.html', context)


@login_required()
def getsalesDueCollectionReportManagerAPI(request):
    """Sales / Due / Collection for a period. All the maths is in collection_report/sales_due_coll.py"""
    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request'}, status=400)

    from .sales_due_coll import build_sales_due_collection

    org_id = request.POST.get('org_id')
    branch_id = request.POST.get('branch_id')
    try:
        due_from = datetime.strptime(request.POST.get('due_from') or '', '%Y-%m-%d').date()
        due_to = datetime.strptime(request.POST.get('due_to') or '', '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': 'Please select a valid From and To date'}, status=400)
    if not org_id or not branch_id:
        return JsonResponse({'error': 'Please select organization and branch'}, status=400)

    data = build_sales_due_collection(org_id, branch_id, due_from, due_to)

    organization = organizationlst.objects.filter(org_id=org_id).first()
    branch = branchslist.objects.filter(branch_id=branch_id).first()
    data.update({
        'org_name': organization.org_name if organization else '',
        'org_address': organization.address if organization else '',
        'org_email': organization.email if organization else '',
        'org_website': organization.website if organization else '',
        'org_hotline': organization.hotline if organization else '',
        'org_fax': organization.fax if organization else '',
        'branch_name': branch.branch_name if branch else '',
        'printed_by': request.user.get_username(),
    })
    return JsonResponse(data)


@login_required()
def billingReportDashboardManagerAPI(request):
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

    return render(request, 'sales_coll_report/billing_report_dashboard.html', context)


@login_required()
def sevenDaysBillingStatusViewManagerAPI(request):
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

    return render(request, 'sales_coll_report/billing_seven_days_status.html', context)


# ===============================================================================================
#   Billing Summary "View details" printable reports (other expense, carrying cost,
#   bank / mobile bank mode wise collections, without invoice bank / mobile bank)
#   Page only: data comes from the existing group-details JSON APIs.
# ===============================================================================================
@login_required()
def billingDetailsReportManagerAPI(request):
    org_id = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')
    organization = organizationlst.objects.filter(org_id=org_id).first() if org_id else None
    branch = branchslist.objects.filter(branch_id=branch_id).first() if branch_id else None

    context = {
        'org_name': organization.org_name if organization else '',
        'org_address': organization.address if organization else '',
        'org_email': organization.email if organization else '',
        'org_website': organization.website if organization else '',
        'org_hotline': organization.hotline if organization else '',
        'org_fax': organization.fax if organization else '',
        'branch_name': branch.branch_name if branch else '',
    }
    return render(request, 'sales_coll_report/billing_details_report.html', context)


@login_required()
def reportSevenDaysBillingManagerAPI(request):

    return render(request, 'sales_coll_report/report_billing_seven_days.html')


# =============================================================================================== 
#   Added on: 12-01-2026
#   Added by: Shariat Sunny
#   Description: Collection Report view For group details (Sales/Coll, Supllier Pay, Refund/others exp/Carring cost etc.)
# =============================================================================================== 
@login_required()
def collectionReportGroupDetailsViewManagerAPI(request):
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
    
    return render(request, 'sales_coll_report/collection_report_group_details.html', context)

# ========================================get group coll. supplier data ========================================
@login_required()
def getGroupCollSupplierDataManagerAPI(request):
    
    start_from = None
    end_from = None

    # Define context here
    combined_data = []

    grand_total_net_collection = 0
    total_collection = 0
    total_due_collection = 0
    total_grand_collection = 0
    total_refund_collection = 0
    total_adjust_collection = 0
    grandtotal_sales = 0
    grand_total_discount = 0
    grand_total_vat_tax = 0
    grand_total_cancel_amt = 0
    grand_total_net_bill = 0
    total_other_exp_amt = 0
    other_exp_mb_amt = 0
    other_exp_b_amt = 0
    total_other_exp_all = 0
    grand_total_collection = 0
    grandtotal_cost = 0
    total_daily_deposit = 0
    deposit_main_branch = 0
    dep_rec_sub_branch = 0
    total_cash_on_hand = 0
    grand_mobile_bank_coll = 0
    grand_total_bank_coll = 0
    grand_total_amt = 0
    grand_ret_total_amt = 0
    grand_mrr_total_amt = 0
    grand_carrying_pay_amt = 0
    grand_bkash_coll_amt = 0
    grand_nagad_coll_amt = 0
    grand_upay_coll_amt = 0
    grand_ucash_coll_amt = 0
    mobile_bank_coll = 0
    net_mobile_bank_coll = 0
    grand_bkash_ref_amt = 0
    grand_nagad_ref_amt = 0
    grand_upay_ref_amt = 0
    grand_ucash_ref_amt = 0
    total_mobile_bank_refund = 0
    grand_mobile_bank = 0
    grand_cheque_coll_amt = 0
    grand_debit_card_coll_amt = 0
    grand_credit_card_coll_amt = 0
    grand_bank_deposit_coll_amt = 0
    total_bank_coll_amt = 0
    net_bank_coll_amt = 0
    grand_cheque_ref_amt = 0
    grand_debit_card_ref_amt = 0
    grand_credit_card_ref_amt = 0
    grand_bank_deposit_ref_amt = 0
    total_bank_refund_amt = 0
    grand_total_bank_coll = 0
    grand_woinvcoll_amt = 0
    grand_woinvcoll_mb_amt = 0
    grand_woinvcoll_b_amt = 0
    grand_regclipay_amt = 0
    grand_regclipay_mb_amt = 0
    grand_regclipay_b_amt = 0
    grand_suppclipay_amt = 0
    grand_suppclipay_mb_amt = 0
    grand_suppclipay_b_amt = 0
    net_collection_cash = 0
    net_sub_total_coll_cash = 0
    total_remaining_collection = 0
    # 
    salary_cash = 0
    salary_bank = 0
    salary_mobile_banking = 0
    loan_cash = 0
    loan_bank = 0
    loan_mobile_banking = 0
    loan_repay_cash = 0
    loan_repay_bank = 0
    loan_repay_mobile_banking = 0

    if request.method == "POST":
        try:
            start_from = request.POST.get('start_from')
            end_from = request.POST.get('end_from')
            org_id = request.POST.get('org_id')
            branch_id = request.POST.get('branch_id')

            # Parse the dates from the request POST data
            start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
            end_from = datetime.strptime(end_from, '%Y-%m-%d').date()

            # Query data from your models
            payments = payment_list.objects.filter(pay_date__range=(start_from, end_from), inv_id__org_id=org_id, inv_id__branch_id=branch_id).all()
            # is_carrying_cost=False
            other_rent_exp = rent_others_exps.objects.filter(other_exps_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id, is_carrying_cost=False).all()
            carrying_cost_buyer = rent_others_exps.objects.filter(is_buyer=True, org_id=org_id, branch_id=branch_id, is_carrying_cost=True).all()
            invoice_details = invoicedtl_list.objects.filter(inv_id__org_id=org_id, inv_id__branch_id=branch_id).all()
            bank_deposits = daily_bank_statement.objects.filter(deposit_date__range=(start_from, end_from), is_bank_statement=True, org_id=org_id, branch_id=branch_id).filter(cash_deposit_q()).all()   # cash-method deposits only, same as Day Close
            daily_cash_on_hand = cash_on_hands.objects.in_range(org_id, branch_id, start_from, end_from)  # date-wise rows of the range; their SUM = range value
            local_purchases = local_purchase.objects.filter(transaction_date__range=(start_from, end_from), is_approved=True, is_cash=True, id_org=org_id, branch_id=branch_id)
            local_purchasedtls = local_purchasedtl.objects.filter(lp_rec_date__range=(start_from, end_from)).select_related('lp_id').all()
            lp_returndtls = lp_return_details.objects.filter(returned_date__range=(start_from, end_from)).select_related('lp_id').all()
            manual_return_rec = manual_return_receive.objects.filter(transaction_date__range=(start_from, end_from), is_approved=True, is_cash=True, id_org=org_id, branch_id=branch_id)
            manu_return_recdtls = manual_return_receivedtl.objects.filter(manu_ret_rec_date__range=(start_from, end_from)).select_related('manu_ret_rec_id').all()
            submit_main_branch = daily_bank_statement.objects.filter(deposit_date__range=(start_from, end_from), is_branch_deposit=True, org_id=org_id, branch_id=branch_id).all()
            deposit_rec_sub_branch = daily_bank_statement.objects.filter(deposit_date__range=(start_from, end_from), is_branch_deposit_receive=True, org_id=org_id, branch_id=branch_id).all()
            carrying_cost_payment = carrying_cost_payments.objects.filter(c_cost_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id).all()
            without_inv_coll = without_invoice_collection.objects.filter(coll_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id).all()
            # registration client
            reg_client_payment = paymentsdtls.objects.filter(pay_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id, is_reg_client=True).all()
            # supplier client
            supplier_client_payment = paymentsdtls.objects.filter(pay_date__range=(start_from, end_from), org_id=org_id, branch_id=branch_id, is_supplier_party=True).all()
            # Fetch the organization and branch details
            organization = organizationlst.objects.filter(org_id=org_id).first()
            branch = branchslist.objects.filter(branch_id=branch_id).first()
            
            # ─────────────────────────────────────────────
            # employeesalary — base filtered queryset
            # ─────────────────────────────────────────────
            salary_qs = employeesalary.objects.filter(
                payment_date__range=(start_from, end_from),
                org_id=org_id,
                payment_branch_id=branch_id,
                is_active=True,
            )

            salary_cash = _cdc_total('hrm.employeesalary', salary_qs, 'payment_mode', 'net_salary', CASH_MODES, start_from, end_from, org_id, branch_id)
            salary_bank = _cdc_total('hrm.employeesalary', salary_qs, 'payment_mode', 'net_salary', BANK_MODES, start_from, end_from, org_id, branch_id)
            salary_mobile_banking = _cdc_total('hrm.employeesalary', salary_qs, 'payment_mode', 'net_salary', MOBILE_BANKING_MODES, start_from, end_from, org_id, branch_id)

            # ─────────────────────────────────────────────
            # LoanTransaction — common base filter (date/org/branch/active)
            #    loan_type is applied separately below for disbursement vs repayment
            # ─────────────────────────────────────────────
            loan_base_qs = LoanTransaction.objects.filter(
                transaction_date__range=(start_from, end_from),
                org_id=org_id,
                payment_branch_id=branch_id,
                is_active=True,
            )

            # ──) LOAN_DISBURSEMENT breakdown ──
            loan_disb_qs = loan_base_qs.filter(loan_type=LoanType.LOAN_DISBURSEMENT)

            loan_cash = _cdc_total('loan_management.loantransaction', loan_disb_qs, 'payment_method', 'amount', CASH_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_DISBURSEMENT)
            loan_bank = _cdc_total('loan_management.loantransaction', loan_disb_qs, 'payment_method', 'amount', BANK_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_DISBURSEMENT)
            loan_mobile_banking = _cdc_total('loan_management.loantransaction', loan_disb_qs, 'payment_method', 'amount', MOBILE_BANKING_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_DISBURSEMENT)

            # ──) LOAN_REPAYMENT breakdown ──
            loan_repay_qs = loan_base_qs.filter(loan_type=LoanType.LOAN_REPAYMENT)

            loan_repay_cash = _cdc_total('loan_management.loantransaction', loan_repay_qs, 'payment_method', 'amount', CASH_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_REPAYMENT)
            loan_repay_bank = _cdc_total('loan_management.loantransaction', loan_repay_qs, 'payment_method', 'amount', BANK_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_REPAYMENT)
            loan_repay_mobile_banking = _cdc_total('loan_management.loantransaction', loan_repay_qs, 'payment_method', 'amount', MOBILE_BANKING_MODES, start_from, end_from, org_id, branch_id, LoanType.LOAN_REPAYMENT)


            # carrying cost payments
            for carrying_pay in carrying_cost_payment:
                carrying_pay_amt = carrying_pay.c_cost_amt
                grand_carrying_pay_amt += carrying_pay_amt
                grand_carrying_pay_amt = round(grand_carrying_pay_amt, 2)
            
            # without invoice collection amt
            for woinvcoll in without_inv_coll:
                woinvcoll_paymode = str(woinvcoll.collection_mode)  # Ensure string comparison
                woinvcoll_amt = woinvcoll.collection_amt or 0  # Handle None values

                if woinvcoll_paymode == '1':  # String comparison
                    grand_woinvcoll_amt += woinvcoll_amt
                    grand_woinvcoll_amt = round(grand_woinvcoll_amt, 2)

                elif woinvcoll_paymode in ['5', '6', '7', '8']:  # String comparison
                    grand_woinvcoll_mb_amt += woinvcoll_amt
                    grand_woinvcoll_mb_amt = round(grand_woinvcoll_mb_amt, 2)

                elif woinvcoll_paymode in ['2', '3', '4', '9']:  # String comparison
                    grand_woinvcoll_b_amt += woinvcoll_amt
                    grand_woinvcoll_b_amt = round(grand_woinvcoll_b_amt, 2)
            
            # registration client payment amt
            for regclipay in reg_client_payment:
                regclipay_paymode = str(regclipay.pay_mode)  # Ensure string comparison
                regclipay_amt = regclipay.pay_amount or 0  # Handle None values

                if regclipay_paymode == '1':  # String comparison
                    grand_regclipay_amt += regclipay_amt
                    grand_regclipay_amt = round(grand_regclipay_amt, 2)

                elif regclipay_paymode in ['5', '6', '7', '8']:  # String comparison
                    grand_regclipay_mb_amt += regclipay_amt
                    grand_regclipay_mb_amt = round(grand_regclipay_mb_amt, 2)

                elif regclipay_paymode in ['2', '3', '4', '9']:  # String comparison
                    grand_regclipay_b_amt += regclipay_amt
                    grand_regclipay_b_amt = round(grand_regclipay_b_amt, 2)
            
            # Supplier client payment amt
            for suppclipay in supplier_client_payment:
                suppclipay_paymode = str(suppclipay.pay_mode)  # Ensure string comparison
                suppclipay_amt = suppclipay.pay_amount or 0  # Handle None values

                if suppclipay_paymode == '1':  # String comparison
                    grand_suppclipay_amt += suppclipay_amt
                    grand_suppclipay_amt = round(grand_suppclipay_amt, 2)

                elif suppclipay_paymode in ['5', '6', '7', '8']:  # String comparison
                    grand_suppclipay_mb_amt += suppclipay_amt
                    grand_suppclipay_mb_amt = round(grand_suppclipay_mb_amt, 2)

                elif suppclipay_paymode in ['2', '3', '4', '9']:  # String comparison
                    grand_suppclipay_b_amt += suppclipay_amt
                    grand_suppclipay_b_amt = round(grand_suppclipay_b_amt, 2)

            # manual return receive 
            for mret_rec in manual_return_rec:
                # Filter manu return recdtls
                manu_ret_rec_details = manu_return_recdtls.filter(manu_ret_rec_id=mret_rec)

                for manurrdtl in manu_ret_rec_details:
                    # Extract relevant attributes
                    mrr_qty = manurrdtl.manu_ret_rec_qty or 0  # Default to 0 if None
                    mrr_price = manurrdtl.unit_price or 0
                    mrr_discount = manurrdtl.dis_percentage or 0

                    # Calculate total amount, discount, and final amount
                    mrr_totalamt = mrr_qty * mrr_price
                    total_mrr_dis_per = mrr_discount / 100
                    total_mrr_dis_amt = mrr_totalamt * total_mrr_dis_per

                    # Accumulate the final amount
                    grand_mrr_total_amt += mrr_totalamt - total_mrr_dis_amt

            for lpdata in local_purchases:
                # Filter purchase details and return details by local purchase ID
                lp_details = local_purchasedtls.filter(lp_id=lpdata)
                lp_return_dtls = lp_returndtls.filter(lp_id=lpdata)

                for detail in lp_details:
                    # Extract relevant attributes
                    lp_qty = detail.lp_rec_qty or 0  # Default to 0 if None
                    lp_price = detail.unit_price or 0
                    lp_discount = detail.dis_percentage or 0

                    # Calculate total amount, discount, and final amount
                    lp_totalamt = lp_qty * lp_price
                    total_lp_dis_per = lp_discount / 100
                    total_dis_amt = lp_totalamt * total_lp_dis_per

                    # Accumulate the final amount
                    grand_total_amt += lp_totalamt - total_dis_amt

                for returndtls in lp_return_dtls:
                    # Fetch the relevant `local_purchasedtl` record for the returned item
                    related_detail = local_purchasedtl.objects.filter(lp_id=returndtls.lp_id, item_id=returndtls.item_id).first()

                    if related_detail:
                        # Extract attributes from the related detail instance
                        lp_ret_qty = returndtls.lp_return_qty or 0
                        lp_ret_can_qty = returndtls.is_cancel_qty or 0
                        lp_ret_price = related_detail.unit_price or 0
                        lp_ret_discount = related_detail.dis_percentage or 0

                        # Calculate total amount, discount, and final amount for return
                        lp_ret_totalamt = (lp_ret_qty - lp_ret_can_qty) * lp_ret_price
                        total_lpret_dis_per = lp_ret_discount / 100
                        total_ret_dis_amt = lp_ret_totalamt * total_lpret_dis_per

                        # Accumulate the return amount
                        grand_ret_total_amt += lp_ret_totalamt - total_ret_dis_amt

            # Sum the diposit rec from sub branch over the date range
            dep_rec_sub_branch = deposit_rec_sub_branch.aggregate(
                total_amount=Sum('deposits_amt')
            )['total_amount'] or 0  # Return 0 if no deposits are found

            # Sum the diposit of the main branch over the date range
            deposit_main_branch = submit_main_branch.aggregate(
                total_amount=Sum('deposits_amt')
            )['total_amount'] or 0  # Return 0 if no deposits are found

            # Sum the deposits_amt over the date range
            total_daily_deposit = bank_deposits.aggregate(
                total_amount=Sum('deposits_amt')
            )['total_amount'] or 0  # Return 0 if no deposits are found

            # Calculate total cash on hand
            total_cash_on_hand = round(sum(float(hands.on_hand_cash or 0) for hands in daily_cash_on_hand), 2)

            # Calculate carrying cost from buyer per inv_id
            buyer_total_cost = carrying_cost_buyer.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                total_cost=Sum(F('other_exps_amt'), output_field=FloatField())
            )

            # Check if invoice_details exist
            if invoice_details.exists():
                
                for invItem in invoice_details.filter(inv_id__in=payments.values_list('inv_id', flat=True)):
                    inv_id = invItem.inv_id.inv_id

                # Calculate total sales per inv_id
                sales_totals = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    total_sales=Sum(F('sales_rate') * F('qty'), output_field=FloatField())
                )

                item_w_discount = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    item_disc=Sum(((F('item_w_dis') / F('qty')) * ((F('qty') - F('is_cancel_qty')))), output_field=FloatField())
                )

                gross_discount = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    gross_disc=Sum(((F('gross_dis') / F('qty')) * ((F('qty') - F('is_cancel_qty')))), output_field=FloatField())
                )

                item_w_gross_vat_tax = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    total_vat_tax=Sum(((F('gross_vat_tax') / F('qty')) * ((F('qty') - F('is_cancel_qty')))), output_field=FloatField())
                )

                cancel_amt = invoice_details.filter(inv_id__in=payments.values_list('inv_id')).values('inv_id').annotate(
                    total_cancel_amt=Sum((F('sales_rate') * F('is_cancel_qty')), output_field=FloatField())
                )
            else:
                # Set all totals to 0.0 if no invoice details are found
                sales_totals = [{'total_sales': 0}]
                item_w_discount = [{'item_disc': 0}]
                gross_discount = [{'gross_disc': 0}]
                item_w_gross_vat_tax = [{'total_vat_tax': 0}]
                cancel_amt = [{'total_cancel_amt': 0}]

            # Create a dictionary to store collections for each inv_id
            collections_by_inv_id = defaultdict(lambda: {
                'total_collection_amt': 0.0,
                'total_due_collection_amt': 0.0,
                'total_refund_collection_amt': 0.0,
                'total_adjust_amt': 0.0,
                'total_sales': 0.0,
                'total_cost': 0.0,
                'item_disc': 0.0,
                'gross_disc': 0.0,
                'total_vat_tax': 0.0,
                'total_cancel_amt': 0.0,
                'total_net_bill': 0.0,
                'total_bkash_coll_amt': 0.0,
                'total_nagad_coll_amt': 0.0,
                'total_upay_coll_amt': 0.0,
                'total_ucash_coll_amt': 0.0,
                'total_bkash_refund_amt': 0.0,
                'total_nagad_refund_amt': 0.0,
                'total_upay_refund_amt': 0.0,
                'total_ucash_refund_amt': 0.0,
                'total_check_coll_amt': 0.0,
                'total_debit_coll_amt': 0.0,
                'total_credit_coll_amt': 0.0,
                'bank_deposit_coll_amt': 0.0,
                'total_check_refund_amt': 0.0,
                'total_debit_refund_amt': 0.0,
                'total_credit_refund_amt': 0.0,
                'bank_deposit_refund_amt': 0.0,
                'bkash_coll_amt': 0.0,
                'nagad_coll_amt': 0.0,
                'upay_coll_amt': 0.0,
                'ucash_coll_amt': 0.0,
                'bkash_ref_amt': 0.0,
                'nagad_ref_amt': 0.0,
                'upay_ref_amt': 0.0,
                'ucash_ref_amt': 0.0,
                'cheque_coll_amt': 0.0,
                'debit_card_coll_amt': 0.0,
                'credit_card_coll_amt': 0.0,
                'bank_deposit_coll_amt': 0.0,
                'cheque_ref_amt': 0.0,
                'debit_card_ref_amt': 0.0,
                'credit_card_ref_amt': 0.0,
                'bank_deposit_ref_amt': 0.0,
                'total_collection_amt_cash': 0.0,
                'total_due_collection_amt_cash': 0.0,
                'total_refund_collection_amt_cash': 0.0,
                'coll_pay_modes': [],
                'ref_pay_modes': [],
                'coll_bank_name_dts': [],
                'ref_bank_name_dts': [],
            })

            # other rent or expence
            # Pay Mode wise (item_pos/exps_paymode.py): Cash -> cash section, Bkash/Nagad/Upay/UCash -> Mobile Bank,
            # Bank Deposit/Cheque/Card -> Bank. Old rows (before Pay Mode) are all Cash.
            _oe_cash, other_exp_mb_amt, other_exp_b_amt = split_by_kind(other_rent_exp)
            total_other_exp_amt += _oe_cash
            total_other_exp_all = round(_oe_cash + other_exp_mb_amt + other_exp_b_amt, 2)

            # Define a Mobile Banking mapping of pay_mode to collection keys
            pay_mode_mobile_bank_key = {
                "5": 'total_bkash_coll_amt',
                "6": 'total_nagad_coll_amt',
                "7": 'total_upay_coll_amt',
                "8": 'total_ucash_coll_amt',
            }

            pay_mode_mobile_bank_key_refund = {
                "5": 'total_bkash_refund_amt',
                "6": 'total_nagad_refund_amt',
                "7": 'total_upay_refund_amt',
                "8": 'total_ucash_refund_amt',
            }

            # Define a Bank mapping of pay_mode to collection keys
            pay_mode_bank_key = {
                "2": 'total_check_coll_amt',
                "3": 'total_debit_coll_amt',
                "4": 'total_credit_coll_amt',
                "9": 'bank_deposit_coll_amt',
            }

            pay_mode_bank_key_refund = {
                "2": 'total_check_refund_amt',
                "3": 'total_debit_refund_amt',
                "4": 'total_credit_refund_amt',
                "9": 'bank_deposit_refund_amt',
            }

            for paymentData in payments:
                # Ensure pay_mode is a string for safe comparison
                pay_mode = str(paymentData.pay_mode).strip()
                bank_name = str(paymentData.bank_name).strip()

                # Ensure collection_mode is a string
                collection_mode = str(paymentData.collection_mode).strip()

                inv_id = paymentData.inv_id

                # Convert pay_amt to a float
                pay_amt = float(paymentData.pay_amt or 0.0)

                # pay_modes gets
                if paymentData.collection_mode in ('1','2'):
                    collections_by_inv_id[inv_id]['coll_pay_modes'].append(pay_mode)
                elif paymentData.collection_mode == "3":
                    collections_by_inv_id[inv_id]['ref_pay_modes'].append(pay_mode)
                    
                # coll bank name dts
                if paymentData.collection_mode in ('1','2'):
                    collections_by_inv_id[inv_id]['coll_bank_name_dts'].append(bank_name)
                # refund bank name dts
                elif paymentData.collection_mode == "3":
                    collections_by_inv_id[inv_id]['ref_bank_name_dts'].append(bank_name)
                
                # collection
                if collection_mode == "1":
                    collections_by_inv_id[inv_id]['total_collection_amt'] += pay_amt
                # due collection
                elif collection_mode == "2":
                    collections_by_inv_id[inv_id]['total_due_collection_amt'] += pay_amt

                # Refund
                elif collection_mode == "3":
                    collections_by_inv_id[inv_id]['total_refund_collection_amt'] += pay_amt
                
                # Adjust collection
                elif collection_mode == "4":
                    collections_by_inv_id[inv_id]['total_adjust_amt'] += pay_amt

                # ================= paymode "1" wise cash pay amt =================
                # cash collection
                if collection_mode == "1" and pay_mode == "1":
                    collections_by_inv_id[inv_id]['total_collection_amt_cash'] += pay_amt
                # cash due collection
                elif collection_mode == "2" and pay_mode == "1":
                    collections_by_inv_id[inv_id]['total_due_collection_amt_cash'] += pay_amt

                # cash Refund
                elif collection_mode == "3" and pay_mode == "1":
                    collections_by_inv_id[inv_id]['total_refund_collection_amt_cash'] += pay_amt
                # ================= paymode "1" wise cash pay amt =================

                # =========================== mobile bank wise collections =====================
                # mobile bank wise collections
                mobile_bank_key = pay_mode_mobile_bank_key.get(pay_mode)
                if mobile_bank_key:
                    if collection_mode in ('1','2'):
                        collections_by_inv_id[inv_id][mobile_bank_key] += pay_amt

                # =========================== mobile bank wise collections Refund=====================
                # mobile bank wise collections Refund
                mobile_bank_key_refund = pay_mode_mobile_bank_key_refund.get(pay_mode)
                if mobile_bank_key_refund:
                    if collection_mode == "3":
                        collections_by_inv_id[inv_id][mobile_bank_key_refund] += pay_amt


                # =========================== bank wise collections =====================
                # bank wise collections
                bank_key = pay_mode_bank_key.get(pay_mode)
                if bank_key:
                    if collection_mode in ('1','2'):
                        collections_by_inv_id[inv_id][bank_key] += pay_amt

                # =========================== bank wise collections Refund =====================
                # bank wise collections Refund
                bank_key_refund = pay_mode_bank_key_refund.get(pay_mode)
                if bank_key_refund:
                    if collection_mode == "3":
                        collections_by_inv_id[inv_id][bank_key_refund] += pay_amt
                        
                existing_date = collections_by_inv_id[inv_id].get('pay_date')
                if not existing_date or paymentData.pay_date > existing_date:
                    collections_by_inv_id[inv_id]['pay_date'] = paymentData.pay_date

            for inv_id, collections in collections_by_inv_id.items():
                # Get total sales for this inv_id from the annotated values
                try:
                    sales_total_entry = sales_totals.get(inv_id=inv_id)
                    total_sales = sales_total_entry['total_sales'] if sales_total_entry else 0
                    collections['total_sales'] = total_sales
                    grandtotal_sales += total_sales
                except ObjectDoesNotExist:
                    total_sales = 0
                    collections['total_sales'] = total_sales
                    grandtotal_sales += total_sales

                try:
                    cost_entry = buyer_total_cost.get(inv_id=inv_id)
                    total_cost = cost_entry['total_cost'] if cost_entry else 0
                    collections['total_cost'] = total_cost
                    grandtotal_cost += total_cost
                except ObjectDoesNotExist:
                    total_cost = 0
                    collections['total_cost'] = total_cost
                    grandtotal_cost += total_cost
                
                # item wise discount
                try:
                    item_disc = item_w_discount.get(inv_id=inv_id)['item_disc'] if item_w_discount else 0
                    collections['item_disc'] = item_disc
                    item_disc = round(item_disc, 2)
                except ObjectDoesNotExist:
                    item_disc = 0
                    collections['item_disc'] = item_disc
                    item_disc = round(item_disc, 2)

                # gross discount
                try:
                    gross_disc = gross_discount.get(inv_id=inv_id)['gross_disc'] if gross_discount else 0
                    collections['gross_disc'] = gross_disc
                    gross_disc = round(gross_disc, 2)
                except ObjectDoesNotExist:
                    gross_disc = 0
                    collections['gross_disc'] = gross_disc
                    gross_disc = round(gross_disc, 2)

                # total discount
                total_discount = collections['item_disc'] + collections['gross_disc']
                total_discount = round(total_discount, 2)
                # total discount sun
                grand_total_discount += total_discount
                grand_total_discount = round(grand_total_discount, 2)

                # total vat tax
                try:
                    total_vat_tax = item_w_gross_vat_tax.get(inv_id=inv_id)['total_vat_tax'] if item_w_gross_vat_tax else 0
                    collections['total_vat_tax'] = total_vat_tax
                    total_vat_tax = round(total_vat_tax, 2)
                    # grand total vat tax
                    grand_total_vat_tax += total_vat_tax
                    grand_total_vat_tax = round(grand_total_vat_tax, 2)
                except ObjectDoesNotExist:
                    total_vat_tax = 0
                    collections['total_vat_tax'] = total_vat_tax
                    total_vat_tax = round(total_vat_tax, 2)
                    # grand total vat tax
                    grand_total_vat_tax += total_vat_tax
                    grand_total_vat_tax = round(grand_total_vat_tax, 2)

                # total cancel amount
                try:
                    total_cancel_amt = cancel_amt.get(inv_id=inv_id)['total_cancel_amt'] if cancel_amt else 0
                    collections['total_cancel_amt'] = total_cancel_amt
                    total_cancel_amt = round(total_cancel_amt, 2)
                    # grand total cancel amount
                    grand_total_cancel_amt += total_cancel_amt
                    grand_total_cancel_amt = round(grand_total_cancel_amt, 2)
                except ObjectDoesNotExist:
                    total_cancel_amt = 0
                    collections['total_cancel_amt'] = total_cancel_amt
                    total_cancel_amt = round(total_cancel_amt, 2)
                    # grand total cancel amount
                    grand_total_cancel_amt += total_cancel_amt
                    grand_total_cancel_amt = round(grand_total_cancel_amt, 2)

                # total net bill
                total_net_bill = ((collections['total_sales'] + collections['total_vat_tax'] + collections['total_cost']) - (collections['item_disc'] + collections['gross_disc']) - collections['total_cancel_amt'])
                total_net_bill = round(total_net_bill, 2)
                # grand total_net_bill
                grand_total_net_bill += total_net_bill
                grand_total_net_bill = round(grand_total_net_bill, 2)

                ################# mobile bank collection #######################
                # bkash coll amt
                bkash_coll_amt = collections['total_bkash_coll_amt']
                grand_bkash_coll_amt += bkash_coll_amt
                grand_bkash_coll_amt = round(grand_bkash_coll_amt, 2)
                # nagad coll amt
                nagad_coll_amt = collections['total_nagad_coll_amt']
                grand_nagad_coll_amt += nagad_coll_amt
                grand_nagad_coll_amt = round(grand_nagad_coll_amt, 2)
                # upay coll amt
                upay_coll_amt = collections['total_upay_coll_amt']
                grand_upay_coll_amt += upay_coll_amt
                grand_upay_coll_amt = round(grand_upay_coll_amt, 2)
                # ucash coll amt
                ucash_coll_amt = collections['total_ucash_coll_amt']
                grand_ucash_coll_amt += ucash_coll_amt
                grand_ucash_coll_amt = round(grand_ucash_coll_amt, 2)

                ################# mobile bank Refund #######################
                # bkash Refund amt
                bkash_ref_amt = collections['total_bkash_refund_amt']
                grand_bkash_ref_amt += bkash_ref_amt
                grand_bkash_ref_amt = round(grand_bkash_ref_amt, 2)
                # nagad Refund amt
                nagad_ref_amt = collections['total_nagad_refund_amt']
                grand_nagad_ref_amt += nagad_ref_amt
                grand_nagad_ref_amt = round(grand_nagad_ref_amt, 2)
                # upay Refund amt
                upay_ref_amt = collections['total_upay_refund_amt']
                grand_upay_ref_amt += upay_ref_amt
                grand_upay_ref_amt = round(grand_upay_ref_amt, 2)
                # ucash Refund amt
                ucash_ref_amt = collections['total_ucash_refund_amt']
                grand_ucash_ref_amt += ucash_ref_amt
                grand_ucash_ref_amt = round(grand_ucash_ref_amt, 2)

                ################# bank collection #######################
                # Cheque coll amt
                cheque_coll_amt = collections['total_check_coll_amt']
                grand_cheque_coll_amt += cheque_coll_amt
                grand_cheque_coll_amt = round(grand_cheque_coll_amt, 2)
                # Debit Card coll amt
                debit_card_coll_amt = collections['total_debit_coll_amt']
                grand_debit_card_coll_amt += debit_card_coll_amt
                grand_debit_card_coll_amt = round(grand_debit_card_coll_amt, 2)
                # Credit Card coll amt
                credit_card_coll_amt = collections['total_credit_coll_amt']
                grand_credit_card_coll_amt += credit_card_coll_amt
                grand_credit_card_coll_amt = round(grand_credit_card_coll_amt, 2)
                # Bank Deposit coll amt
                bank_deposit_coll_amt = collections['bank_deposit_coll_amt']
                grand_bank_deposit_coll_amt += bank_deposit_coll_amt
                grand_bank_deposit_coll_amt = round(grand_bank_deposit_coll_amt, 2)

                ################# bank Refund #######################
                # Cheque Refund amt
                cheque_ref_amt = collections['total_check_refund_amt']
                grand_cheque_ref_amt += cheque_ref_amt
                grand_cheque_ref_amt = round(grand_cheque_ref_amt, 2)
                # Debit Card Refund amt
                debit_card_ref_amt = collections['total_debit_refund_amt']
                grand_debit_card_ref_amt += debit_card_ref_amt
                grand_debit_card_ref_amt = round(grand_debit_card_ref_amt, 2)
                # Credit Card Refund amt
                credit_card_ref_amt = collections['total_credit_refund_amt']
                grand_credit_card_ref_amt += credit_card_ref_amt
                grand_credit_card_ref_amt = round(grand_credit_card_ref_amt, 2)
                # Bank Deposit Refund amt
                bank_deposit_ref_amt = collections['bank_deposit_refund_amt']
                grand_bank_deposit_ref_amt += bank_deposit_ref_amt
                grand_bank_deposit_ref_amt = round(grand_bank_deposit_ref_amt, 2)

                ########################################
                grand_collection = collections['total_collection_amt'] + collections['total_due_collection_amt']
                grand_collection = round(grand_collection, 2)
                # total net collection
                total_net_collection = ((collections['total_collection_amt'] + collections['total_due_collection_amt']) - (collections['total_refund_collection_amt']))
                total_net_collection = round(total_net_collection, 2)

                # total collection amt
                collection = collections['total_collection_amt']
                collection = round(collection, 2)
                total_collection += collection
                total_collection = round(total_collection, 2)

                # total due collection amt
                due_collection = collections['total_due_collection_amt']
                due_collection = round(due_collection, 2)
                total_due_collection += due_collection
                total_due_collection = round(total_due_collection, 2)

                # total collection amt + total due collection amt
                total_grand_collection += grand_collection
                total_grand_collection = round(total_grand_collection, 2)

                # total refund collection
                refund_collection = collections['total_refund_collection_amt']
                refund_collection = round(refund_collection, 2)
                total_refund_collection += refund_collection
                total_refund_collection = round(total_refund_collection, 2)


                # total Adjust collection
                adjust_collection = collections['total_adjust_amt']
                adjust_collection = round(adjust_collection, 2)
                total_adjust_collection += adjust_collection
                total_adjust_collection = round(total_adjust_collection, 2)

                # grand total net collection
                grand_total_net_collection += total_net_collection
                grand_total_net_collection = round(grand_total_net_collection, 2)

                # ================== Actual net cash collections ================
                net_collection_cash = ((collections['total_collection_amt_cash'] + collections['total_due_collection_amt_cash']) - (collections['total_refund_collection_amt_cash']))
                net_collection_cash = round(net_collection_cash, 2)

                # grand total net collection cash
                net_sub_total_coll_cash += net_collection_cash
                net_sub_total_coll_cash = round(net_sub_total_coll_cash, 2)
                # ================== Actual net cash collections ================

                combined_data.append({
                    'inv_id': inv_id.inv_id,  # Assuming inv_id is the primary key
                    'inv_no': inv_id.inv_no or str(inv_id.inv_id),
                    'invoice_date': inv_id.invoice_date.strftime('%Y-%m-%d'),
                    'pay_date': collections['pay_date'].strftime('%Y-%m-%d') if collections.get('pay_date') else '',
                    'customer_name': inv_id.customer_name,
                    'address': inv_id.address,
                    'mobile_number': inv_id.mobile_number,
                    'coll_pay_modes': collections['coll_pay_modes'],
                    'ref_pay_modes': collections['ref_pay_modes'],
                    # 'bank_name_dts': collections['bank_name_dts'],
                    'coll_bank_name_dts': collections['coll_bank_name_dts'],
                    'ref_bank_name_dts': collections['ref_bank_name_dts'],
                    # Include other relevant fields similarly
                    'total_sales': total_sales,
                    'total_cost': total_cost,
                    'total_discount': total_discount,
                    'total_vat_tax': total_vat_tax,
                    'total_cancel_amt': total_cancel_amt,
                    'total_net_bill': total_net_bill,
                    'total_collection_amt': collections['total_collection_amt'],
                    'total_due_collection_amt': collections['total_due_collection_amt'],
                    'total_refund_collection_amt': collections['total_refund_collection_amt'],
                    'total_adjust_amt': collections['total_adjust_amt'],
                    'grand_collection': grand_collection,
                    'total_net_collection': total_net_collection,
                    # pay mode wise amounts of this invoice (read only, used by the billing detail reports)
                    'mode_coll_amt': {
                        '2': round(collections.get('total_check_coll_amt', 0) or 0, 2),
                        '3': round(collections.get('total_debit_coll_amt', 0) or 0, 2),
                        '4': round(collections.get('total_credit_coll_amt', 0) or 0, 2),
                        '9': round(collections.get('bank_deposit_coll_amt', 0) or 0, 2),
                        '5': round(collections.get('total_bkash_coll_amt', 0) or 0, 2),
                        '6': round(collections.get('total_nagad_coll_amt', 0) or 0, 2),
                        '7': round(collections.get('total_upay_coll_amt', 0) or 0, 2),
                        '8': round(collections.get('total_ucash_coll_amt', 0) or 0, 2),
                    },
                    'mode_ref_amt': {
                        '2': round(collections.get('total_check_refund_amt', 0) or 0, 2),
                        '3': round(collections.get('total_debit_refund_amt', 0) or 0, 2),
                        '4': round(collections.get('total_credit_refund_amt', 0) or 0, 2),
                        '9': round(collections.get('bank_deposit_refund_amt', 0) or 0, 2),
                        '5': round(collections.get('total_bkash_refund_amt', 0) or 0, 2),
                        '6': round(collections.get('total_nagad_refund_amt', 0) or 0, 2),
                        '7': round(collections.get('total_upay_refund_amt', 0) or 0, 2),
                        '8': round(collections.get('total_ucash_refund_amt', 0) or 0, 2),
                    },
                })
            
            # mobile bank collection
            mobile_bank_coll = grand_bkash_coll_amt + grand_nagad_coll_amt + grand_upay_coll_amt + grand_ucash_coll_amt
            net_mobile_bank_coll = ((mobile_bank_coll + grand_woinvcoll_mb_amt + loan_repay_mobile_banking) - (grand_regclipay_mb_amt + grand_suppclipay_mb_amt + other_exp_mb_amt + salary_mobile_banking + loan_mobile_banking))
            
            # mobile bank refund and grand collection
            total_mobile_bank_refund = grand_bkash_ref_amt + grand_nagad_ref_amt + grand_upay_ref_amt + grand_ucash_ref_amt
            grand_mobile_bank = net_mobile_bank_coll - total_mobile_bank_refund
            grand_mobile_bank_coll = round(grand_mobile_bank, 2)
            
            # bank collection
            total_bank_coll_amt = grand_cheque_coll_amt + grand_debit_card_coll_amt + grand_credit_card_coll_amt + grand_bank_deposit_coll_amt
            net_bank_coll_amt = ((total_bank_coll_amt + grand_woinvcoll_b_amt + loan_repay_bank) - (grand_regclipay_b_amt + grand_suppclipay_b_amt + other_exp_b_amt + salary_bank + loan_bank))
                        
            # bank refund and grand collection 
            total_bank_refund_amt = grand_cheque_ref_amt + grand_debit_card_ref_amt + grand_credit_card_ref_amt + grand_bank_deposit_ref_amt
            grand_bank_coll = net_bank_coll_amt - total_bank_refund_amt
            grand_total_bank_coll = round(grand_bank_coll, 2)
            
            # grand total calculations
            grand_total_collection = ((net_sub_total_coll_cash + grand_ret_total_amt + dep_rec_sub_branch + grand_woinvcoll_amt + loan_repay_cash) - (total_other_exp_amt + grand_carrying_pay_amt + grand_total_amt + grand_mrr_total_amt + grand_regclipay_amt + grand_suppclipay_amt + salary_cash + loan_cash))
            grand_total_collection = round(grand_total_collection, 2)
            
            # Remaining Collection from Total Net Collection
            # Cash Transfer (Shop to Home) leaves the drawer like a deposit (not a bank deposit)
            home_transfer = home_transfer_total(org_id, branch_id, start_from, end_from)
            total_remaining_collection = (grand_total_collection - (deposit_main_branch + total_daily_deposit + home_transfer))
            total_remaining_collection = round(total_remaining_collection, 2)
            # Branch-wise daily cash: opening = previous day's counted closing + extra opening cash; cash on hand = opening + remaining
            _cp = cash_position(org_id, branch_id, start_from, end_from, total_remaining_collection)
            total_cash_on_hand = _cp['total_cash_on_hand']

            data = {
                'combined_data': combined_data,
                'total_collection': total_collection,
                'total_due_collection': total_due_collection,
                'total_grand_collection': total_grand_collection,
                'total_refund_collection': total_refund_collection,
                'total_adjust_collection': total_adjust_collection,
                'grand_total_net_collection': grand_total_net_collection,
                'grandtotal_sales': grandtotal_sales,
                'grand_total_discount': grand_total_discount,
                'grand_total_vat_tax': grand_total_vat_tax,
                'grand_total_cancel_amt': grand_total_cancel_amt,
                'grand_total_net_bill': grand_total_net_bill,
                'total_other_exp_amt': total_other_exp_amt,
                'other_exp_mb_amt': other_exp_mb_amt,
                'other_exp_b_amt': other_exp_b_amt,
                'total_other_exp_all': total_other_exp_all,
                'grand_carrying_pay_amt': grand_carrying_pay_amt,
                'grand_total_collection': grand_total_collection,
                'total_remaining_collection': total_remaining_collection,
                'grandtotal_cost': grandtotal_cost,
                'total_daily_deposit': total_daily_deposit,
                'deposit_main_branch': deposit_main_branch,
                'home_transfer': home_transfer,
                'dep_rec_sub_branch': dep_rec_sub_branch,
                'total_cash_on_hand': total_cash_on_hand,
                **_cp,
                'grand_total_amt': grand_total_amt,
                'grand_ret_total_amt': grand_ret_total_amt,
                'grand_mrr_total_amt': grand_mrr_total_amt,
                'grand_bkash_coll_amt': grand_bkash_coll_amt,
                'grand_nagad_coll_amt': grand_nagad_coll_amt,
                'grand_upay_coll_amt': grand_upay_coll_amt,
                'grand_ucash_coll_amt': grand_ucash_coll_amt,
                'mobile_bank_coll': mobile_bank_coll,
                'net_mobile_bank_coll': net_mobile_bank_coll,
                'grand_bkash_ref_amt': grand_bkash_ref_amt,
                'grand_nagad_ref_amt': grand_nagad_ref_amt,
                'grand_upay_ref_amt': grand_upay_ref_amt,
                'grand_ucash_ref_amt': grand_ucash_ref_amt,
                'total_mobile_bank_refund': total_mobile_bank_refund,
                'grand_mobile_bank_coll': grand_mobile_bank_coll,
                'grand_cheque_coll_amt': grand_cheque_coll_amt,
                'grand_debit_card_coll_amt': grand_debit_card_coll_amt,
                'grand_credit_card_coll_amt': grand_credit_card_coll_amt,
                'grand_bank_deposit_coll_amt': grand_bank_deposit_coll_amt,
                'total_bank_coll_amt': total_bank_coll_amt,
                'net_bank_coll_amt': net_bank_coll_amt,
                'grand_cheque_ref_amt': grand_cheque_ref_amt,
                'grand_debit_card_ref_amt': grand_debit_card_ref_amt,
                'grand_credit_card_ref_amt': grand_credit_card_ref_amt,
                'grand_bank_deposit_ref_amt': grand_bank_deposit_ref_amt,
                'total_bank_refund_amt': total_bank_refund_amt,
                'grand_total_bank_coll': grand_total_bank_coll,
                'grand_total_bank_coll': grand_total_bank_coll,
                'grand_woinvcoll_amt': grand_woinvcoll_amt,
                'grand_woinvcoll_mb_amt': grand_woinvcoll_mb_amt,
                'grand_woinvcoll_b_amt': grand_woinvcoll_b_amt,
                'grand_regclipay_amt': grand_regclipay_amt,
                'grand_regclipay_mb_amt': grand_regclipay_mb_amt,
                'grand_regclipay_b_amt': grand_regclipay_b_amt,
                'grand_suppclipay_amt': grand_suppclipay_amt,
                'grand_suppclipay_mb_amt': grand_suppclipay_mb_amt,
                'grand_suppclipay_b_amt': grand_suppclipay_b_amt,
                'net_sub_total_coll_cash': net_sub_total_coll_cash,
                # 
                'salary_cash': salary_cash,
                'salary_bank': salary_bank,
                'salary_mobile_banking': salary_mobile_banking,
                # 
                'loan_cash': loan_cash,
                'loan_bank': loan_bank,
                'loan_mobile_banking': loan_mobile_banking,
                # 
                'loan_repay_cash': loan_repay_cash,
                'loan_repay_bank': loan_repay_bank,
                'loan_repay_mobile_banking': loan_repay_mobile_banking,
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
        
        except Exception as e:
            # Log the exception
            print("An error occurred:", e)
            return JsonResponse({'error': str(e)}, status=500)
            # return JsonResponse({'error': 'An error occurred while processing the request'}, status=500)
    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)
    
    
@login_required()
def getSupplierPaymentsDataManagerAPI(request):

    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request'}, status=400)

    try:
        start_from = datetime.strptime(request.POST.get('start_from'), '%Y-%m-%d').date()
        end_from   = datetime.strptime(request.POST.get('end_from'), '%Y-%m-%d').date()
        org_id     = request.POST.get('org_id')
        branch_id  = request.POST.get('branch_id')

        payments = paymentsdtls.objects.select_related(
            'supplier_id'
        ).filter(
            is_supplier_party=True,
            org_id__org_id=org_id,
            branch_id__branch_id=branch_id,
            pay_date__range=(start_from, end_from)
        ).order_by('supplier_id__supplier_name', 'pay_date')

        data = []

        for p in payments:
            data.append({
                'supplier_name': p.supplier_id.supplier_name if p.supplier_id else '',
                'supplier_phone': p.supplier_id.phone if p.supplier_id else '',
                'supplier_address': p.supplier_id.address if p.supplier_id else '',
                'descriptions': p.descriptions or '-',
                'pay_id': p.pay_id,
                'pay_date': p.pay_date.strftime('%Y-%m-%d'),
                'bank_name': p.bank_name or '-',
                'pay_amount': round(p.pay_amount or 0, 2),
            })

        return JsonResponse({'data': data})

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required()
def getSalaryAndLoanDataManagerAPI(request):

    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request'}, status=400)

    try:
        start_from_raw = request.POST.get('start_from')
        end_from_raw   = request.POST.get('end_from')
        org_id         = request.POST.get('org_id')
        branch_id      = request.POST.get('branch_id')

        if not start_from_raw or not end_from_raw:
            return JsonResponse({'error': 'start_from and end_from are required'}, status=400)

        start_from = datetime.strptime(start_from_raw, '%Y-%m-%d').date()
        end_from   = datetime.strptime(end_from_raw, '%Y-%m-%d').date()

        # ---------------------------------------------------------
        # 1) SALARY DATA
        # ---------------------------------------------------------
        salary_qs = employeesalary.objects.filter(
            is_active=True,
            payment_date__gte=start_from,
            payment_date__lte=end_from,
        ).select_related('emp_id', 'org_id', 'payment_branch_id')

        if org_id:
            salary_qs = salary_qs.filter(org_id=org_id)
        if branch_id:
            salary_qs = salary_qs.filter(payment_branch_id=branch_id)

        try:   # salary changed after its day was closed: shown as the correction register says (finance_accounts/closedday.py)
            from finance_accounts.closedday import report_rows
            salary_qs, salary_extra = report_rows('hrm.employeesalary', salary_qs, start_from, end_from, org_id, branch_id)
        except Exception as e:
            print('closed day correction (salary rows) error:', e)
            salary_extra = []

        salary_data = []
        for s in salary_qs:
            salary_data.append({
                'id': s.salary_id,
                'date': s.payment_date.strftime('%Y-%m-%d') if s.payment_date else '',
                'name': str(s.emp_id) if s.emp_id else '',
                'year': s.salary_year,
                'month': s.month_name,
                'type': s.get_salary_type_display() if s.salary_type else '',
                'pay_mode': s.get_payment_mode_display() if s.payment_mode is not None else '',
                'amount': float(s.net_salary),
            })

        # ---------------------------------------------------------
        # 2) LOAN DATA — only LOAN_DISBURSEMENT (1) and LOAN_REPAYMENT (2)
        # ---------------------------------------------------------
        loan_qs = LoanTransaction.objects.filter(
            is_active=True,
            transaction_date__gte=start_from,
            transaction_date__lte=end_from,
            loan_type__in=[LoanType.LOAN_DISBURSEMENT, LoanType.LOAN_REPAYMENT],
        ).select_related('employee', 'org_id', 'payment_branch_id')

        if org_id:
            loan_qs = loan_qs.filter(org_id=org_id)
        if branch_id:
            loan_qs = loan_qs.filter(payment_branch_id=branch_id)

        try:
            from finance_accounts.closedday import report_rows
            loan_qs, loan_extra = report_rows('loan_management.loantransaction', loan_qs, start_from, end_from, org_id, branch_id)
        except Exception as e:
            print('closed day correction (loan rows) error:', e)
            loan_extra = []

        loan_data = []
        for l in loan_qs:
            loan_data.append({
                'id': l.loan_trans_id,
                'date': l.transaction_date.strftime('%Y-%m-%d') if l.transaction_date else '',
                'name': str(l.employee) if l.employee else '',
                'type': l.get_loan_type_display(),
                'pay_mode': l.get_payment_method_display() if l.payment_method is not None else '',
                'amount': float(l.amount),
            })

        salary_data += salary_extra
        loan_data += loan_extra
        return JsonResponse({
            'salary_data': salary_data,
            'loan_data': loan_data,
        })

    except ValueError:
        return JsonResponse({'error': 'Invalid date format, expected YYYY-MM-DD'}, status=400)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)    

@login_required()
def getRegClientPaymentsDataManagerAPI(request):

    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request method'}, status=400)

    try:
        start_from = request.POST.get('start_from')
        end_from   = request.POST.get('end_from')
        org_id     = request.POST.get('org_id')
        branch_id  = request.POST.get('branch_id')

        if not all([start_from, end_from, org_id, branch_id]):
            return JsonResponse({'error': 'Missing required parameters'}, status=400)

        start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
        end_from   = datetime.strptime(end_from, '%Y-%m-%d').date()

        regPayments_qs = (
            paymentsdtls.objects
            .select_related('reg_id')
            .filter(
                is_reg_client=True,
                org_id__org_id=org_id,
                branch_id__branch_id=branch_id,
                pay_date__range=(start_from, end_from)
            )
            .order_by('reg_id__full_name', 'pay_date', 'pay_id')
        )

        data = []
        total_pay_amount = 0

        for p in regPayments_qs:
            amt = round(p.pay_amount or 0, 2)
            total_pay_amount += amt

            data.append({
                'pay_id': p.pay_id,
                'pay_date': p.pay_date.strftime('%Y-%m-%d'),
                'full_name': p.reg_id.full_name if p.reg_id else '',
                'reg_mobile_number': p.reg_id.mobile_number if p.reg_id else '',
                'reg_address': p.reg_id.address if p.reg_id else '',
                'descriptions': p.descriptions or '-',
                'bank_name': p.bank_name or '-',
                'pay_amount': amt,
            })

        return JsonResponse({
            'data': data,
            'total_pay_amount': round(total_pay_amount, 2)
        })

    except ValueError:
        return JsonResponse({'error': 'Invalid date format'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
    

@login_required()
def getOtherExpenceDataManagerAPI(request):

    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request method'}, status=400)

    try:
        # ------------------ Get & validate inputs ------------------
        start_from = request.POST.get('start_from')
        end_from   = request.POST.get('end_from')
        org_id     = request.POST.get('org_id')
        branch_id  = request.POST.get('branch_id')

        if not all([start_from, end_from, org_id, branch_id]):
            return JsonResponse({'error': 'Missing required parameters'}, status=400)

        start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
        end_from   = datetime.strptime(end_from, '%Y-%m-%d').date()

        # ------------------ Query ------------------
        others_exps_qs = (
            rent_others_exps.objects
            .filter(
                is_carrying_cost=False,
                is_canceled=False,
                org_id__org_id=org_id,
                branch_id__branch_id=branch_id,
                other_exps_date__range=(start_from, end_from)
            )
            .select_related('lookup_id', 'bank_id')
            .order_by('other_exps_date', 'other_exps_id')
        )
        # optional: only one Pay Mode kind (cash / mb / bank), e.g. from the Cash, Mobile Bank or Bank section
        pay_kind = (request.POST.get('pay_kind') or '').strip().lower()

        # ------------------ Build response ------------------
        data = []
        total_other_expense = 0
        kind_totals = {'cash': 0.0, 'mb': 0.0, 'bank': 0.0}

        for o in others_exps_qs:
            kind = mode_kind(o.pay_mode)
            if pay_kind in kind_totals and kind != pay_kind:
                continue
            amt = round(o.other_exps_amt or 0, 2)
            total_other_expense += amt
            kind_totals[kind] += amt

            data.append({
                'other_exps_id': o.other_exps_id,
                'other_exps_date': o.other_exps_date.strftime('%Y-%m-%d'),
                'exps_type': o.lookup_id.name if o.lookup_id_id and o.lookup_id else '-',
                'other_exps_reason': o.other_exps_reason or '-',
                'pay_mode': norm_mode(o.pay_mode),
                'pay_mode_name': mode_name(o.pay_mode),
                'bank_name': (('%s %s' % (o.bank_id.bank_name or '', o.bank_id.account_no or '')).strip() if o.bank_id_id and o.bank_id else '-'),
                'pay_reference': o.pay_reference or o.pay_mob_number or '-',
                'other_exps_amt': amt,
            })

        total_other_expense = round(total_other_expense, 2)

        return JsonResponse({
            'data': data,
            'total_other_expense': total_other_expense,
            'total_cash': round(kind_totals['cash'], 2),
            'total_mobile_bank': round(kind_totals['mb'], 2),
            'total_bank': round(kind_totals['bank'], 2),
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
    
    
@login_required()
def getCarringCostDataManagerAPI(request):

    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request method'}, status=400)

    try:
        # ------------------ Get & validate inputs ------------------
        start_from = request.POST.get('start_from')
        end_from   = request.POST.get('end_from')
        org_id     = request.POST.get('org_id')
        branch_id  = request.POST.get('branch_id')

        if not all([start_from, end_from, org_id, branch_id]):
            return JsonResponse({'error': 'Missing required parameters'}, status=400)

        start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
        end_from   = datetime.strptime(end_from, '%Y-%m-%d').date()

        # ------------------ Query ------------------
        carring_cost_qs = (
            carrying_cost_payments.objects
            .select_related('driver_id')
            .filter(
                org_id__org_id=org_id,
                branch_id__branch_id=branch_id,
                is_canceled=False,
                c_cost_date__range=(start_from, end_from)
            )
            .order_by('c_cost_date', 'c_cost_id')
        )

        # ------------------ Build response ------------------
        data = []
        tot_c_cost_amt = 0.0

        for c in carring_cost_qs:
            amt = round(float(c.c_cost_amt or 0), 2)
            tot_c_cost_amt += amt

            data.append({
                'c_cost_id': c.c_cost_id,
                'c_cost_date': c.c_cost_date.strftime('%Y-%m-%d'),
                'pay_inv_date': c.pay_inv_date.strftime('%Y-%m-%d') if c.pay_inv_date else '-',
                'driver_name': c.driver_id.driver_name if c.driver_id else '-',
                'driver_phone': c.driver_id.phone if c.driver_id else '-',
                'descriptions': c.descriptions or '-',
                'c_cost_amt': amt,
            })

        return JsonResponse({
            'data': data,
            'tot_c_cost_amt': round(tot_c_cost_amt, 2)
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)
    
    
@login_required()
def getWithoutInvoiceCollectionDataAPI(request):
    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request method'}, status=400)

    try:
        # ---------------- Get inputs ----------------
        start_from = request.POST.get('start_from')
        end_from = request.POST.get('end_from')
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')

        if not all([start_from, end_from, org_id]):
            return JsonResponse({'error': 'Missing required parameters'}, status=400)

        start_from = datetime.strptime(start_from, '%Y-%m-%d').date()
        end_from = datetime.strptime(end_from, '%Y-%m-%d').date()

        # ---------------- Query ----------------
        collections_qs = without_invoice_collection.objects.select_related('reg_id').filter(
            org_id__org_id=org_id,
            coll_date__range=(start_from, end_from)
        )

        if branch_id:
            collections_qs = collections_qs.filter(branch_id__branch_id=branch_id)

        collections_qs = collections_qs.order_by('coll_date', 'wo_coll_id')

        # ---------------- Build response ----------------
        data = []
        total_coll_amt = 0

        for c in collections_qs:
            amt = round(c.collection_amt or 0, 2)
            total_coll_amt += amt

            data.append({
                'wo_coll_id': c.wo_coll_id,
                'coll_date': c.coll_date.strftime('%Y-%m-%d'),
                'full_name': c.reg_id.full_name if c.reg_id else c.customer_name,
                'mobile_number': c.reg_id.mobile_number if c.reg_id else c.customer_mobile,
                'descriptions': c.descriptions or '-',
                'bank_name': c.bank_name or '-',
                'collection_amt': amt,
                'collection_mode': str(c.collection_mode),
            })

        return JsonResponse({
            'data': data,
            'total_coll_amt': round(total_coll_amt, 2)
        })

    except ValueError:
        return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

# ======================================== invoice details (modal on group details report) ========================================
# Read only: shows one bill's items, payments and carrying cost. Totals follow the same formulas as the receipt (item_pos.views.receipt).
@login_required()
def getCollInvoiceDetailsAPI(request):
    from item_pos.invoice_no import resolve_invoice_pk
    inv_pk = resolve_invoice_pk((request.GET.get('inv_id') or '').strip())
    inv = invoice_list.objects.filter(inv_id=inv_pk).first() if inv_pk else None
    if not inv:
        return JsonResponse({'success': False, 'errmsg': 'Invoice not found'})
    user = request.user
    if not user.is_superuser and getattr(user, 'org_id', None) and inv.org_id_id and str(inv.org_id_id) != str(user.org_id):
        return JsonResponse({'success': False, 'errmsg': 'Invoice not found'})

    start_from = request.GET.get('start_from') or ''
    end_from = request.GET.get('end_from') or ''

    pay_mode_map = {'1': 'Cash', '2': 'Cheque', '3': 'Debit Card', '4': 'Credit Card', '5': 'Bkash',
                    '6': 'Nagad', '7': 'Upay', '8': 'UCash', '9': 'Bank Deposit'}
    coll_mode_map = {'1': 'Collection', '2': 'Due Collection', '3': 'Refund', '4': 'Adjust'}

    # ---- items (same maths as the receipt) ----
    items, returns = [], []
    grand_total = grand_gross_dis = grand_gross_vat_tax = 0
    total_qty = 0
    for d in invoicedtl_list.objects.filter(inv_id=inv).select_related('item_id', 'item_uom_id', 'store_id').order_by('is_return', 'invdtl_id'):
        qty = d.qty or 0
        cancel_qty = d.is_cancel_qty or 0
        net_qty = qty - cancel_qty
        ratio_cancel = (cancel_qty / qty) if qty else 0
        ratio_net = (net_qty / qty) if qty else 0
        item_w_dis_net = (d.item_w_dis or 0) * ratio_net
        total_amount = ((d.sales_rate or 0) * net_qty) - ((d.item_w_dis or 0) - (d.item_w_dis or 0) * ratio_cancel)
        grand_total += total_amount
        grand_gross_dis += (d.gross_dis or 0) - (d.gross_dis or 0) * ratio_cancel
        grand_gross_vat_tax += (d.gross_vat_tax or 0) - (d.gross_vat_tax or 0) * ratio_cancel
        try:
            uom = d.item_uom_id.item_uom_name if d.item_uom_id else (d.item_id.item_uom_id.item_uom_name if d.item_id and d.item_id.item_uom_id else '')
        except Exception:
            uom = ''
        row = {
            'item_name': d.item_name or (d.item_id.item_name if d.item_id else ''),
            'item_no': getattr(d.item_id, 'item_no', '') if d.item_id else '',
            'store': d.store_id.store_name if d.store_id else '',
            'uom': uom,
            'qty': round(qty, 3),
            'cancel_qty': round(cancel_qty, 3),
            'net_qty': round(net_qty, 3),
            'rate': round(d.sales_rate or 0, 2),
            'item_dis': round(item_w_dis_net, 2),
            'amount': round(total_amount, 2),
            'cancel_reason': d.cancel_reason or '',
        }
        if d.is_return:
            row['net_qty'] = round(abs(net_qty), 3)
            row['amount'] = round(abs(total_amount), 2)
            row['item_dis'] = round(abs(item_w_dis_net), 2)
            returns.append(row)
        else:
            total_qty += net_qty
            items.append(row)

    buyer_cost = seller_cost = 0
    carrying = []
    for c in rent_others_exps.objects.filter(inv_id=inv).filter(Q(is_buyer=True) | Q(is_seller=True)):
        if c.is_buyer:
            buyer_cost += c.other_exps_amt or 0
        if c.is_seller:
            seller_cost += c.other_exps_amt or 0
        carrying.append({'date': c.other_exps_date.strftime('%Y-%m-%d') if c.other_exps_date else '',
                         'reason': c.other_exps_reason or '', 'by': 'Buyer' if c.is_buyer else 'Seller',
                         'amount': round(c.other_exps_amt or 0, 2), 'canceled': c.is_canceled})

    net_total_amt = round((grand_total + grand_gross_vat_tax + buyer_cost) - grand_gross_dis, 1)

    # ---- payments ----
    sums = {'1': 0, '2': 0, '3': 0, '4': 0}
    payments = []
    for p in payment_list.objects.filter(inv_id=inv).order_by('pay_date', 'pay_id'):
        cm = str(p.collection_mode or '')
        if cm in sums:
            sums[cm] += p.pay_amt or 0
        pdate = p.pay_date.strftime('%Y-%m-%d') if p.pay_date else ''
        payments.append({
            'pay_id': p.pay_id,
            'pay_date': pdate,
            'pay_mode': pay_mode_map.get(str(p.pay_mode), p.pay_mode or ''),
            'pay_mode_id': str(p.pay_mode or ''),
            'collection_mode': coll_mode_map.get(cm, cm),
            'collection_mode_id': cm,
            'amount': round(p.pay_amt or 0, 2),
            'bank_name': p.bank_name or '',
            'card_info': p.card_info or '',
            'mobile': p.pay_mob_number or '',
            'reference': p.pay_reference or '',
            'remarks': p.remarks or p.descriptions or '',
            'in_period': bool(start_from and end_from and pdate and start_from <= pdate <= end_from),
        })
    total_collection_amt = sums['1'] + sums['2']
    total_net_collection = (total_collection_amt + sums['4']) - sums['3']
    net_due_amt = round((net_total_amt - sums['4']) - (total_collection_amt - sums['3']), 0)

    creator = ''
    if inv.ss_creator:
        creator = ('%s %s' % (inv.ss_creator.first_name or '', inv.ss_creator.last_name or '')).strip() or str(inv.ss_creator)

    return JsonResponse({
        'success': True,
        'invoice': {
            'inv_id': inv.inv_id,
            'inv_no': inv.inv_no or str(inv.inv_id),
            'invoice_date': inv.invoice_date.strftime('%Y-%m-%d') if inv.invoice_date else '',
            'customer_name': inv.customer_name or '',
            'mobile_number': inv.mobile_number or '',
            'address': inv.address or '',
            'order_no': inv.order_no or '',
            'remarks': inv.remarks or '',
            'branch': inv.branch_id.branch_name if inv.branch_id else '',
            'is_cancel': inv.is_cancel,
            'is_register': inv.is_register,
            'created_by': creator,
            'created_on': inv.ss_created_on.strftime('%Y-%m-%d %I:%M %p') if inv.ss_created_on else '',
        },
        'items': items,
        'returns': returns,
        'carrying': carrying,
        'payments': payments,
        'totals': {
            'total_qty': round(total_qty, 3),
            'items_total': round(grand_total, 2),
            'gross_dis': round(grand_gross_dis, 2),
            'gross_vat_tax': round(grand_gross_vat_tax, 2),
            'buyer_carrying': round(buyer_cost, 2),
            'seller_carrying': round(seller_cost, 2),
            'net_bill': net_total_amt,
            'collection': round(sums['1'], 2),
            'due_collection': round(sums['2'], 2),
            'refund': round(sums['3'], 2),
            'adjust': round(sums['4'], 2),
            'net_collection': round(total_net_collection, 2),
            'due': net_due_amt,
        },
    })
