import os, json, sys
from django.conf import settings
from PIL import Image
from io import BytesIO
from collections import defaultdict
from datetime import date, datetime, timedelta
from django.db.models import Q, F, Sum, Prefetch, ExpressionWrapper, fields, FloatField, Value
from django.db import models
from django.db.models.functions import Coalesce
from django.db.models import OuterRef, Subquery
from django.shortcuts import render, get_object_or_404
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.dateparse import parse_date
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from organizations.models import branchslist, organizationlst
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps, without_invoice_collection
from clients_transection.models import opening_balance, paymentsdtls
from local_purchase.models import local_purchase, local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receive, manual_return_receivedtl
from . models import in_registrations
from user_setup.models import access_list, lookup_values
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def customerRegistrationManagerAPI(request):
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
        'billingBtn_access': billingBtn_access,
    }
    return render(request, 'registration/registration.html', context)

@login_required()
def regReportManagerAPI(request):
    # URL params
    org_id = request.GET.get('org_id')
    is_active = request.GET.get('is_active')  # দরকার হলে পরে ব্যবহার করবে

    org = None
    if org_id:
        org = get_object_or_404(organizationlst, org_id=org_id)

    context = {
        'is_active': is_active,
        'org': org,
        'org_id': org.org_id if org else '',
        'org_name': org.org_name if org else '',
        'email': org.email if org else '',
        'fax': org.fax if org else '',
        'website': org.website if org else '',
        'hotline': org.hotline if org else '',
        'phone': org.phone if org else '',
        'address': org.address if org else '',
    }
    
    return render(request, 'registration/reg_report.html', context)

# add Registration modal
@login_required()
def addRegistrationModelManageAPI(request):
    user = request.user

    division_name = 'division'
    district_name = 'district'
    upazila_name = 'upazila'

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

    divisions = lookup_values.objects.filter(identify_code=division_name).all()
    districts = lookup_values.objects.filter(identify_code=district_name).all()
    upazilas = lookup_values.objects.filter(identify_code=upazila_name).all()

    context = {
        'divisions': divisions,
        'districts': districts,
        'upazilas': upazilas,
        'org_list': org_list,
    }
    return render(request, 'registration/add_registration.html', context)


@login_required()
def saveRegistrationsAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    reg_id = data.get('reg_id')

    try:
        with transaction.atomic():
            # Check if reg_id is provided for an update or add operation
            if reg_id and reg_id.isnumeric() and int(reg_id) > 0:
                reg_data = in_registrations.objects.get(reg_id=reg_id)
                check_phone = in_registrations.objects.exclude(reg_id=reg_id).filter(
                    mobile_number=data.get('mobile_number')).exists()

                if check_phone:
                    return JsonResponse({'success': False, 'errmsg': 'Mobile Number Already Exists'})
            else:
                check_phone = in_registrations.objects.filter(
                    mobile_number=data.get('mobile_number')).exists()

                if check_phone:
                    return JsonResponse({'success': False, 'errmsg': 'Mobile Number Already Exists'})

                reg_data = in_registrations()

            # Update or set the fields based on request data
            reg_data.full_name = data.get('full_name')
            reg_data.gender = data.get('gender')
            reg_data.marital_status = data.get('marital_status')
            reg_data.mobile_number = data.get('mobile_number')
            reg_data.dateofbirth = data.get('dateofbirth')
            reg_data.blood_group = data.get('blood_group')
            reg_data.patient_type = data.get('patient_type')
            reg_data.co_name = data.get('co_name')
            reg_data.co_relationship = data.get('co_relationship')
            reg_data.co_mobile_number = data.get('co_mobile_number')
            reg_data.division = data.get('division')
            reg_data.district = data.get('district')
            reg_data.thana_upazila = data.get('thana_upazila')
            reg_data.address = data.get('address')
            reg_data.occupation = data.get('occupation')
            reg_data.religion = data.get('religion')
            reg_data.nationality = data.get('nationality')
            reg_data.email = data.get('email')
            reg_data.identity_mark = data.get('identity_mark')
            reg_data.father_name = data.get('father_name')
            reg_data.mother_name = data.get('mother_name')
            reg_data.emergency_con_name = data.get('emergency_con_name')
            reg_data.emergency_con_mobile = data.get('emergency_con_mobile')
            reg_data.emergency_con_rel = data.get('emergency_con_rel')
            reg_data.emergency_con_address = data.get('emergency_con_address')

            if data.get('org_id'):
                org_obj = organizationlst.objects.get(
                    org_id=data.get('org_id'))
                reg_data.org_id = org_obj

            # Handle image if provided
            if 'customer_img' in request.FILES:
                logo_file = request.FILES['customer_img']
                logo_image = Image.open(logo_file)
                if logo_image.mode in ('RGBA', 'LA') or (logo_image.mode == 'P' and 'transparency' in logo_image.info):
                    logo_image = logo_image.convert('RGB')
                logo_image.thumbnail((300, 300))
                output = BytesIO()
                logo_image.save(output, format='JPEG')
                output.seek(0)
                filename = default_storage.save(
                    'customer_imgs/' + logo_file.name, ContentFile(output.read()))
                if reg_data.customer_img and reg_data.customer_img.name != filename:
                    default_storage.delete(reg_data.customer_img.path)
                reg_data.customer_img = filename

            reg_data.ss_creator = request.user
            reg_data.ss_modifier = request.user
            reg_data.save()

            resp['success'] = True
            resp['msg'] = "Data saved successfully"

    except Exception as e:
        resp['success'] = False
        resp['errmsg'] = str(e)

    return JsonResponse(resp)

@login_required()
def getRegReportDataManagerAPI(request):
    reg_list = in_registrations.objects.all()

    # Retrieve filter parameters from the frontend
    is_active = request.GET.get('is_active', None)
    org_id = request.GET.get('org_id', None)

    # Create an empty filter dictionary to store dynamic filter conditions
    filter_conditions = {}

    # Apply filters based on conditions
    if is_active is not None:
        # Only filter if the value is not '1', meaning we don't filter when 'All' is selected
        if is_active == 'true':
            filter_conditions['is_active'] = True
        elif is_active == 'false':
            filter_conditions['is_active'] = False

    if org_id is not None and org_id != 'None':
        filter_conditions['org_id'] = org_id

    # Apply dynamic filters to reg_list
    reg_data = reg_list.filter(**filter_conditions)

    # Convert reg data to a list of dictionaries
    regs_data = []
    for reg in reg_data:
        org_name = ''
        customer_img_url = ''

        if reg.org_id:
            org_name = reg.org_id.org_name

        if reg.customer_img:
            customer_img_url = reg.customer_img.url

        regs_data.append({
            'reg_id': reg.reg_id,
            'customer_no': reg.customer_no,
            'full_name': reg.full_name,
            'customer_img': customer_img_url,
            'gender': reg.gender,
            'marital_status': reg.marital_status,
            'mobile_number': reg.mobile_number,
            'dateofbirth': reg.dateofbirth,
            'blood_group': reg.blood_group,
            'org_name': org_name,
            'patient_type': reg.patient_type,
            'reg_date': reg.reg_date,
            'address': reg.address,
            'is_active': reg.is_active,
        })

    # Return the filtered data as JSON
    return JsonResponse({'regs_data': regs_data})


@login_required
def getCustomerRegistrationsListAPI(request):

    org_id    = request.GET.get('org_id')
    is_active = request.GET.get('is_active')
    search    = request.GET.get('search', '').strip()
    page      = int(request.GET.get('page', 1))
    limit     = int(request.GET.get('limit', 10))

    if not org_id:
        return JsonResponse({'regs_data': [], 'total_items': 0, 'page': 1, 'limit': limit})

    try:
        reg_list = in_registrations.objects.filter(org_id=org_id)

        if is_active == 'true':
            reg_list = reg_list.filter(is_active=True)
        elif is_active == 'false':
            reg_list = reg_list.filter(is_active=False)

        if search:
            reg_list = reg_list.filter(
                Q(full_name__icontains=search)   |
                Q(customer_no__icontains=search) |
                Q(mobile_number__icontains=search)
            )

        total_items = reg_list.count()

        # ✅ আগে সব data নাও — slice করার আগে
        reg_list = reg_list.select_related('org_id')

        regs_data = []
        for reg in reg_list:
            customer_img_url = reg.customer_img.url if reg.customer_img else ''
            regs_data.append({
                'reg_id'        : str(reg.reg_id),   # ✅ string
                'customer_no'   : reg.customer_no,
                'full_name'     : reg.full_name,
                'customer_img'  : customer_img_url,
                'gender'        : reg.gender,
                'marital_status': reg.marital_status,
                'mobile_number' : reg.mobile_number,
                'dateofbirth'   : str(reg.dateofbirth) if reg.dateofbirth else '',
                'blood_group'   : reg.blood_group,
                'reg_date'      : str(reg.reg_date) if reg.reg_date else '',
                'address'       : reg.address,
                'is_active'     : reg.is_active,
            })

        # ── Balance JSON file load ──────────────────────────────────────────
        save_dir  = os.path.join(settings.BASE_DIR, 'reg_client_due_bal')
        bal_path  = os.path.join(save_dir, 'reg_client_due_bal.json')
        bal_map   = {}

        if os.path.exists(bal_path):
            try:
                with open(bal_path, 'r', encoding='utf-8') as f:
                    bal_list = json.load(f)
                bal_map = {
                    str(item['reg_id']): float(item.get('balance', 0.0))
                    for item in bal_list
                }
            except (json.JSONDecodeError, OSError):
                bal_map = {}

        # ✅ Balance অনুযায়ী descending sort — pagination এর আগে
        regs_data.sort(
            key=lambda r: bal_map.get(str(r['reg_id']), 0.0),
            reverse=True
        )

        # ✅ Sort এর পরে pagination slice
        start     = (page - 1) * limit
        end       = start + limit
        regs_data = regs_data[start:end]

        return JsonResponse({
            'regs_data'  : regs_data,
            'total_items': total_items,
            'page'       : page,
            'limit'      : limit,
        })

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


@login_required()
def editRegistrationModelManageAPI(request):
    user = request.user

    division_name = 'division'
    district_name = 'district'
    upazila_name = 'upazila'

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

        reg_data = {}
    if request.method == 'GET':
        data = request.GET
        reg_id = ''
        if 'reg_id' in data:
            reg_id = data['reg_id']
        if reg_id.isnumeric() and int(reg_id) > 0:
            reg_data = in_registrations.objects.filter(reg_id=reg_id).first()

    divisions = lookup_values.objects.filter(identify_code=division_name).all()
    districts = lookup_values.objects.filter(identify_code=district_name).all()
    upazilas = lookup_values.objects.filter(identify_code=upazila_name).all()

    context = {
        'reg_data': reg_data,
        'org_list': org_list,
        'divisions': divisions,
        'districts': districts,
        'upazilas': upazilas,
    }
    return render(request, 'registration/edit_registration.html', context)


@login_required()
def activeRegistrationManagerAPI(request):
    reg_data = {}
    if request.method == 'GET':
        data = request.GET
        reg_id = ''
        if 'reg_id' in data:
            reg_id = data['reg_id']
        if reg_id.isnumeric() and int(reg_id) > 0:
            reg_data = in_registrations.objects.filter(reg_id=reg_id).first()

    context = {
        'reg_data': reg_data,
    }
    return render(request, 'registration/active_registrations.html', context)


@login_required()
def activeRegSubmissionAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    reg_id = data.get('reg_id')

    try:
        with transaction.atomic():
            # Retrieve the in_registrations object based on reg_id
            reg_data = in_registrations.objects.get(reg_id=reg_id)

            # Update the fields
            reg_data.is_active = True
            reg_data.ss_modifier = request.user  # Set the user who is modifying

            reg_data.save()  # Save the changes to the database

            resp['success'] = True
            resp['msg'] = "Customer Activated successfully"

    except in_registrations.DoesNotExist:
        resp['errmsg'] = "Registration not found"
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)


@login_required()
def inactiveRegistrationManagerAPI(request):
    reg_data = {}
    if request.method == 'GET':
        data = request.GET
        reg_id = ''
        if 'reg_id' in data:
            reg_id = data['reg_id']
        if reg_id.isnumeric() and int(reg_id) > 0:
            reg_data = in_registrations.objects.filter(reg_id=reg_id).first()

    context = {
        'reg_data': reg_data,
    }
    return render(request, 'registration/inactive_registrations.html', context)


@login_required()
def inactiveRegSubmissionAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    reg_id = data.get('reg_id')

    try:
        with transaction.atomic():
            # Retrieve the in_registrations object based on reg_id
            reg_data = in_registrations.objects.get(reg_id=reg_id)

            # Update the fields
            reg_data.is_active = False
            reg_data.ss_modifier = request.user  # Set the user who is modifying

            reg_data.save()  # Save the changes to the database

            resp['success'] = True
            resp['msg'] = "Customer inactivated successfully"

    except in_registrations.DoesNotExist:
        resp['errmsg'] = "Registration not found"
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)


@login_required()
def searchCustomerRegistrationAPI(request):
    data = []

    org_id_wise_filter = request.GET.get('org_filter', '')
    search_query = request.GET.get('query', '')

    # Initialize an empty Q object for dynamic filters
    filter_kwargs = Q()

    # Add org_id filter condition if provided
    if org_id_wise_filter:
        filter_kwargs &= Q(org_id=org_id_wise_filter)

    # Add search condition for name, customerNo, or mobileNumber
    if search_query:
        filter_kwargs &= (
            Q(full_name__icontains=search_query) |
            Q(customer_no__icontains=search_query) |
            Q(mobile_number__icontains=search_query)
        )

    # Apply filters and fetch the data
    reg_data = in_registrations.objects.filter(
        is_active=True).filter(filter_kwargs)

    for reg in reg_data:
        data.append({
            'reg_id': reg.reg_id,
            'customer_no': reg.customer_no,
            'full_name': reg.full_name,
            'mobile_number': reg.mobile_number,
        })

    return JsonResponse({'data': data})


@login_required()
def selectCustomerRegistrationDtlsAPI(request):
    if request.method == 'GET' and 'selectedRegister' in request.GET:
        selected_register_id = request.GET.get('selectedRegister')

        try:
            selected_register = in_registrations.objects.get(
                reg_id=selected_register_id)

            register_details = {
                'reg_id': selected_register.reg_id,
                'customer_no': selected_register.customer_no,
                'full_name': selected_register.full_name,
                'mobile_number': selected_register.mobile_number or '',
                'gender': selected_register.gender or '',
                'address': selected_register.address or '',
                'emergency_person': selected_register.emergency_con_name or '',
                'emergency_mobile': selected_register.emergency_con_mobile or '',
            }

            return JsonResponse({'data': register_details})
        except in_registrations.DoesNotExist:
            return JsonResponse({'error': 'Registration not found'}, status=404)
    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)
    

@login_required()
def regClientSummaryReportsAPI(request, reg_id=None):
    user = request.user

    if user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(
            is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    reg_data = in_registrations.objects.filter(
        is_active=True, reg_id=reg_id).first()

    # je user print korche tar digital signature ("Prepared By" er upore dekhabe)
    try:
        from user_setup.signature import _sign_of
        my_sign = _sign_of(user)
    except Exception:
        my_sign = ''

    context = {
        'org_data': org_list,
        'reg_data': reg_data,
        'my_sign': my_sign,
    }

    return render(request, 'reg_client_reports/clients_summary_report.html', context)


@login_required()
def regClientsDetailsReportsAPI(request, reg_id=None):
    user = request.user

    if user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(
            is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    reg_data = in_registrations.objects.filter(
        is_active=True, reg_id=reg_id).first()

    # je user print korche tar digital signature ("Prepared By" er upore dekhabe)
    try:
        from user_setup.signature import _sign_of
        my_sign = _sign_of(user)
    except Exception:
        my_sign = ''

    context = {
        'org_data': org_list,
        'reg_data': reg_data,
        'my_sign': my_sign,
    }

    return render(request, 'reg_client_reports/clients_details_report.html', context)


@login_required()
def regClientsForDueReportsAPI(request):
    user = request.user

    if user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(
            is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    # je user print korche tar digital signature ("Prepared By" er upore dekhabe)
    try:
        from user_setup.signature import _sign_of
        my_sign = _sign_of(user)
    except Exception:
        my_sign = ''

    context = {
        'org_data': org_list,
        'my_sign': my_sign,
    }

    return render(request, 'reg_client_reports/reg_client_dues_report.html', context)

# ====================================xxxx clients Ledger Account Reports xxxx====================================

# get clients transaction summary
@login_required()
def getClientsTransactionsSummaryAPI(request):

    if request.method == "GET":
        reg_id = request.GET.get('reg_id')
        org_id = request.GET.get('org_id')

        combined_data = _clients_trans_summary_rows(reg_id, org_id)

        # speed: the collection page only needs the Balance. balance_only=1 sends just that number
        # (same rows, same order, same maths as the page's own JS loop) instead of the whole 270 kB list.
        if request.GET.get('balance_only') == '1':
            return JsonResponse({'balance': _clients_trans_summary_balance(combined_data)})

        data = {
            'combined_data': combined_data,
        }

        return JsonResponse(data, safe=False)

    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)


def _js_parse_float(v):
    # same result as JS parseFloat() on the JSON value (null -> NaN)
    if v is None:
        return float('nan')
    try:
        return float(v)
    except (TypeError, ValueError):
        return float('nan')


def _js_is_nan(v):
    # same result as JS isNaN() on the JSON value (null -> false, number string -> false)
    if v is None:
        return False
    try:
        return float(v) != float(v)
    except (TypeError, ValueError):
        return True


def _clients_trans_summary_balance(combined_data):
    """Balance exactly as reg_client_collections.html worked it out in JS (same order of adding)."""
    import math
    t_op_dr = t_op_cr = t_tr_dr = t_tr_cr = 0.0
    balance = 0.0
    for t in combined_data:
        if not _js_is_nan(t.get('op_debit_amt')):
            t_op_dr += _js_parse_float(t.get('op_debit_amt'))
        if not _js_is_nan(t.get('op_credit_amt')):
            t_op_cr += _js_parse_float(t.get('op_credit_amt'))
        if not _js_is_nan(t.get('trns_debit_amt')):
            t_tr_dr += _js_parse_float(t.get('trns_debit_amt'))
        if not _js_is_nan(t.get('trns_credit_amt')):
            t_tr_cr += _js_parse_float(t.get('trns_credit_amt'))
        balance = (t_op_dr + t_tr_dr) - (t_op_cr + t_tr_cr)
    if math.isnan(balance) or math.isinf(balance):
        return None  # page shows NaN, same as before
    return balance


def _clients_trans_summary_rows(reg_id, org_id):
    combined_data = []
    # Filter credited opening transactions
    opening_credited = opening_balance.objects.filter(
        reg_id=int(reg_id), is_credited=True)
    if org_id and org_id.isdigit():
        opening_credited = opening_credited.filter(org_id=int(org_id))

    for open_cr in opening_credited:
        combined_data.append({
            'trans_id': open_cr.opb_id,
            'trans_date': open_cr.opb_date,
            'ac_head': 'Opening Balance (Cr.)',
            'op_debit_amt': '0',
            'op_credit_amt': open_cr.opb_amount,
            'trns_debit_amt': '0',
            'trns_credit_amt': '0',
        })

    # Filter debited opening transactions
    opening_debited = opening_balance.objects.filter(
        reg_id=int(reg_id), is_debited=True)
    if org_id and org_id.isdigit():
        opening_debited = opening_debited.filter(org_id=int(org_id))
    for open_deb in opening_debited:
        combined_data.append({
            'trans_id': open_deb.opb_id,
            'trans_date': open_deb.opb_date,
            'ac_head': 'Opening Balance (Dr.)',
            'op_debit_amt': open_deb.opb_amount,
            'op_credit_amt': '0',
            'trns_debit_amt': '0',
            'trns_credit_amt': '0',
        })

    # payments transections
    payments_details = paymentsdtls.objects.filter(
        reg_id=int(reg_id), is_reg_client=True)
    if org_id and org_id.isdigit():
        payments_details = payments_details.filter(org_id=int(org_id))
    for paydtls in payments_details:
        combined_data.append({
            'trans_id': paydtls.pay_id,
            'trans_date': paydtls.pay_date,
            'ac_head': 'Payments (Dr.)',
            'op_debit_amt': '0',
            'op_credit_amt': '0',
            'trns_debit_amt': paydtls.pay_amount,
            'trns_credit_amt': '0',
        })

    # ====================== without invoice colleection ======================
    # without invoice colleection transections
    woinvcoll_details = without_invoice_collection.objects.filter(
        reg_id=int(reg_id))
    if org_id and org_id.isdigit():
        woinvcoll_details = woinvcoll_details.filter(org_id=int(org_id))
    for woinvcoll in woinvcoll_details:
        combined_data.append({
            'trans_id': woinvcoll.wo_coll_id,
            'trans_date': woinvcoll.coll_date,
            'ac_head': 'Without Invoice Collections (Dr.)/(Cr.)',
            'op_debit_amt': '0',
            'op_credit_amt': '0',
            'trns_debit_amt': '0',
            'trns_credit_amt': woinvcoll.collection_amt,
        })

    # Query data from your models
    # speed: branch comes in the same query (select_related) and lines/costs in bulk, no per-row queries
    invoices = invoice_list.objects.filter(
        org_id=org_id, reg_id=reg_id).select_related('branch_id').prefetch_related(
        'invoicedtl_list_set',
        Prefetch('rent_others_exps_set', queryset=rent_others_exps.objects.filter(is_buyer=True), to_attr='cost_buyers')
    )
    paymentsData = payment_list.objects.filter(
        inv_id__org_id=int(org_id), inv_id__reg_id=int(reg_id)).select_related('inv_id__branch_id')
    local_purchases = local_purchase.objects.filter(
        id_org=org_id, reg_id=reg_id, is_approved=True).select_related('branch_id').prefetch_related(
        Prefetch('local_purchasedtl_set',
                 queryset=local_purchasedtl.objects.select_related('item_id__item_uom_id').order_by('pk')),
        Prefetch('lp_id2lprdtl',
                 queryset=lp_return_details.objects.select_related('item_id__item_uom_id').order_by('pk')),
    )
    manu_return_receive = manual_return_receive.objects.filter(
        id_org=org_id, reg_id=reg_id, is_approved=True).select_related('branch_id').prefetch_related(
        'manual_return_receivedtl_set'
    )

    # =========================== Manual Return Received ===========================
    for returnRecdata in manu_return_receive:
        # Reset grand total for each returnRecdata (invoice)
        grand_mrr_total = 0

        branch_name = returnRecdata.branch_id.branch_name

        # manual return receive dtls
        mrr_details = returnRecdata.manual_return_receivedtl_set.all()

        for mrrdetail in mrr_details:

            # Calculate the total amount for the current row
            total_mrr_amount = mrrdetail.unit_price * mrrdetail.manu_ret_rec_qty

            # Calculate the discount for the current row
            dis_mrr_percent = mrrdetail.dis_percentage or 0
            total_mrr_dis_percent = dis_mrr_percent / 100
            total_mrr_dis_amt = total_mrr_amount * total_mrr_dis_percent

            # Calculate the total after discount for the current row
            row_mrr_totalAmount = total_mrr_amount - total_mrr_dis_amt

            # Add to the grand total for the current lp_data
            grand_mrr_total += row_mrr_totalAmount

        # Append invoice-wise data to the combined_data list
        if returnRecdata.is_credit and grand_mrr_total > 0:
            combined_data.append({
                'trans_id': returnRecdata.manu_ret_rec_no,
                'trans_date': returnRecdata.transaction_date,
                'ac_head': 'Return Receive (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': grand_mrr_total,
            })
        else:
            combined_data.append({
                'trans_id': returnRecdata.manu_ret_rec_no,
                'trans_date': returnRecdata.transaction_date,
                'ac_head': 'Return Receive (Non-Current Asset) (In Cash)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': grand_mrr_total,
                'trns_credit_amt': grand_mrr_total,
            })
        # =========================== Manual Return Received End ===========================

    # =========================== Local Purchase ===========================
    for lp_data in local_purchases:
        # Reset grand total for each lp_data (invoice)
        grand_lp_total = 0
        grand_lp_return_total = 0
        grand_lp_returntotal_can = 0
        pur_details = []
        pur_return_details = []
        pur_return_dtls_can = []

        branch_name = lp_data.branch_id.branch_name

        # local purchase
        lp_details = lp_data.local_purchasedtl_set.all()

        for lpdetail in lp_details:

            pur_details.append({
                'item_id': lpdetail.item_id.item_id,
                'item_name': lpdetail.item_id.item_name,
                'uom': lpdetail.item_id.item_uom_id.item_uom_name,
                'sales_rate': lpdetail.unit_price,
                'qty': lpdetail.lp_rec_qty,
                'dis_perc': lpdetail.dis_percentage if lpdetail.dis_percentage else 0,
            })

            # Calculate the total amount for the current row
            total_amount = lpdetail.unit_price * lpdetail.lp_rec_qty

            # Calculate the discount for the current row
            dis_percent = lpdetail.dis_percentage or 0
            total_dis_percent = dis_percent / 100
            total_dis_amt = total_amount * total_dis_percent

            # Calculate the total after discount for the current row
            row_totalAmount = total_amount - total_dis_amt

            # Add to the grand total for the current lp_data
            grand_lp_total += row_totalAmount

        # Append invoice-wise data to the combined_data list
        if lp_data.is_credit and grand_lp_total > 0:
            combined_data.append({
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'ac_head': 'Purchase (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': grand_lp_total,
                'details_data': '',
            })
        else:
            combined_data.append({
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'ac_head': 'Purchase (Non-Current Asset) (In Cash)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': grand_lp_total,
                'trns_credit_amt': grand_lp_total,
                'details_data': '',
            })

        # local purchase return
        lp_returndtls = [r for r in lp_data.lp_id2lprdtl.all() if r.is_returned]  # prefetched, no extra query
        # first purchase line per item (same as .filter(item_id=..).first(), which picks the lowest pk)
        lp_first_dtl = {}
        for d in lp_data.local_purchasedtl_set.all():
            if d.item_id_id not in lp_first_dtl:
                lp_first_dtl[d.item_id_id] = d

        lpreturnQty = 0

        for lpreturn in lp_returndtls:
            lpreturnQty = lpreturn.lp_return_qty or 0

            if lpreturnQty > 0:
                # Get corresponding local_purchasedtl entry for unit price and discount
                lp_dtl = lp_first_dtl.get(lpreturn.item_id_id)
                if not lp_dtl:
                    continue  # Skip if no matching purchase detail found

                pur_return_details.append({
                    'item_id': lpreturn.item_id.item_id,
                    'item_name': lpreturn.item_id.item_name,
                    'uom': lpreturn.item_id.item_uom_id.item_uom_name,
                    'sales_rate': lp_dtl.unit_price,
                    'qty': lpreturnQty,
                    'dis_perc': lp_dtl.dis_percentage or 0,
                })

                # Calculate the total amount for the current row
                total_return_amt = lp_dtl.unit_price * lpreturnQty

                # Calculate the discount
                total_return_dis_amt = total_return_amt * \
                    ((lp_dtl.dis_percentage or 0) / 100)

                # Calculate the row total after discount
                row_return_totalAmount = total_return_amt - total_return_dis_amt

                # Add to the grand total
                grand_lp_return_total += row_return_totalAmount

        # Only add data if grand_lp_return_total is greater than 0
        if grand_lp_return_total > 0:
            entry = {
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'details_data': '',
            }

            # Set ac_head and transaction amounts based on credit or cash
            if lp_data.is_credit:
                entry.update({
                    'ac_head': 'Purchase Return (Non-Current Asset) (Cr.)',
                    'branch': branch_name,
                    'trns_debit_amt': grand_lp_return_total,
                    'trns_credit_amt': '0',
                })
            else:
                entry.update({
                    'ac_head': 'Purchase Return (Non-Current Asset) (In Cash)',
                    'branch': branch_name,
                    'trns_debit_amt': grand_lp_return_total,
                    'trns_credit_amt': grand_lp_return_total,
                })

            # Append the entry to data
            combined_data.append(entry)

        # local purchase return cancel ****************
        lp_returndtls_cancel = [r for r in lp_data.lp_id2lprdtl.all() if r.is_canceled]  # prefetched, no extra query

        lpreturnQtyCancel = 0

        for lpreturnCancel in lp_returndtls_cancel:
            lpreturnQtyCancel = lpreturnCancel.is_cancel_qty or 0

            if lpreturnQtyCancel > 0:
                # Get corresponding local_purchasedtl entry for unit price and discount
                lp_dtlCancel = lp_first_dtl.get(lpreturnCancel.item_id_id)
                if not lp_dtlCancel:
                    continue  # Skip if no matching purchase detail found

                pur_return_dtls_can.append({
                    'item_id': lpreturnCancel.item_id.item_id,
                    'item_name': lpreturnCancel.item_id.item_name,
                    'uom': lpreturnCancel.item_id.item_uom_id.item_uom_name,
                    'sales_rate': lp_dtlCancel.unit_price,
                    'qty': lpreturnQtyCancel,
                    'dis_perc': lp_dtlCancel.dis_percentage or 0,
                })

                # Calculate the total amount for the current row
                total_returnamt_cancel = lp_dtlCancel.unit_price * lpreturnQtyCancel

                # Calculate the discount
                total_return_disamt_cancel = total_returnamt_cancel * \
                    ((lp_dtlCancel.dis_percentage or 0) / 100)

                # Calculate the row total after discount
                row_return_totalAmount_cancel = total_returnamt_cancel - total_return_disamt_cancel

                # Add to the grand total
                grand_lp_returntotal_can += row_return_totalAmount_cancel

        # Only add data if grand_lp_returntotal_can is greater than 0
        if grand_lp_returntotal_can > 0:
            entry = {
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'details_data': '',
            }

            # Set ac_head and transaction amounts based on credit or cash
            if lp_data.is_credit:
                entry.update({
                    'ac_head': 'Purchase Return Cancel (Cr.)',
                    'branch': branch_name,
                    'trns_debit_amt': '0',
                    'trns_credit_amt': grand_lp_returntotal_can,
                })
            else:
                entry.update({
                    'ac_head': 'Purchase Return Cancel (In Cash)',
                    'branch': branch_name,
                    'trns_debit_amt': grand_lp_returntotal_can,
                    'trns_credit_amt': grand_lp_returntotal_can,
                })

            # Append the entry to data
            combined_data.append(entry)
        # =========================== Local Purchase end ===========================

    # =========================== Invoice Details ===========================
    for invoice in invoices:
        details = invoice.invoicedtl_list_set.all()
        cost_buyer = invoice.cost_buyers

        branch_name = invoice.branch_id.branch_name

        # Initialize invoice-wise totals
        grand_total = 0
        grand_total_dis = 0
        grand_vat_tax = 0
        grand_cancel_amt = 0
        grand_total_gross_dis = 0
        total_discount_sum = 0
        total_cost_amt = 0
        grand_can_total_dis = 0
        grand_can_total_gross_dis = 0
        can_total_discount_sum = 0
        grand_can_vat_tax = 0
        total_can_net_bill = 0

        for buyer in cost_buyer:
            cost_amt = buyer.other_exps_amt
            total_cost_amt += cost_amt

        # Item rate over invoice items
        item_total = sum(detail.sales_rate *
                         detail.qty for detail in details)
        grand_total += item_total

        # item wise Discount calculation
        item_w_dis = sum((detail.item_w_dis / detail.qty)
                         * detail.qty for detail in details)

        grand_total_dis += item_w_dis
        grand_total_dis = round(grand_total_dis, 2)

        # cancel item wise Discount calculation
        can_item_w_dis = sum(
            (detail.item_w_dis / detail.qty) * detail.is_cancel_qty for detail in details)

        grand_can_total_dis += can_item_w_dis
        grand_can_total_dis = round(grand_can_total_dis, 2)

        # gross Discount calculation
        total_gross_dis = sum(
            (detail.gross_dis / detail.qty) * detail.qty for detail in details)

        grand_total_gross_dis += total_gross_dis
        grand_total_gross_dis = round(grand_total_gross_dis, 2)

        # cancel gross Discount calculation
        can_total_gross_dis = sum(
            (detail.gross_dis / detail.qty) * detail.is_cancel_qty for detail in details)

        grand_can_total_gross_dis += can_total_gross_dis
        grand_can_total_gross_dis = round(grand_can_total_gross_dis, 2)

        # total Discount sum
        total_discount_sum = grand_total_dis + grand_total_gross_dis
        total_discount_sum = round(total_discount_sum, 2)

        # total cancel Discount sum
        can_total_discount_sum = grand_can_total_dis + grand_can_total_gross_dis
        can_total_discount_sum = round(can_total_discount_sum, 2)

        # VAT tax calculation
        item_wise_total_vat_tax = sum(
            (detail.gross_vat_tax / detail.qty) * detail.qty for detail in details)

        grand_vat_tax += item_wise_total_vat_tax
        grand_vat_tax = round(grand_vat_tax, 2)

        # cancel VAT tax calculation
        can_item_wise_total_vat_tax = sum(
            (detail.gross_vat_tax / detail.qty) * detail.is_cancel_qty for detail in details)

        grand_can_vat_tax += can_item_wise_total_vat_tax
        grand_can_vat_tax = round(grand_can_vat_tax, 2)

        # Cancel amount calculation
        total_item_cancel_amt = sum(
            detail.sales_rate * detail.is_cancel_qty for detail in details)
        grand_cancel_amt += total_item_cancel_amt

        # Calculate total net bill for this invoice
        total_net_bill = ((grand_total + grand_vat_tax +
                          total_cost_amt) - total_discount_sum)
        total_net_bill = round(total_net_bill, 2)

        # Calculate total cancel net bill for this invoice
        total_can_net_bill = (
            (grand_cancel_amt + grand_can_vat_tax) - can_total_discount_sum)
        total_can_net_bill = round(total_can_net_bill, 2)

        # Append invoice-wise data to the combined_data list
        combined_data.append({
            'trans_id': invoice.inv_id,
            'trans_date': invoice.invoice_date,
            'ac_head': 'Sales (Non-Current Asset) (Dr.)',
            'branch': branch_name,
            'op_debit_amt': '0',
            'op_credit_amt': '0',
            'trns_debit_amt': total_net_bill,
            'trns_credit_amt': '0',
        })

        if total_can_net_bill > 0:
            combined_data.append({
                'trans_id': invoice.inv_id,
                'trans_date': invoice.invoice_date,
                'ac_head': 'Sales Return (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': total_can_net_bill,
            })

    for payment in paymentsData:
        branch_name = payment.inv_id.branch_id.branch_name if payment.inv_id and payment.inv_id.branch_id else ''
        if payment.collection_mode == "1":
            combined_data.append({
                'trans_id': payment.inv_id.inv_id,
                'trans_date': payment.pay_date,
                'ac_head': 'Collection (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': payment.pay_amt,
            })

        elif payment.collection_mode == "2":
            combined_data.append({
                'trans_id': payment.inv_id.inv_id,
                'trans_date': payment.pay_date,
                'ac_head': 'Due Collection (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': payment.pay_amt,

            })

        elif payment.collection_mode == "3":
            combined_data.append({
                'trans_id': payment.inv_id.inv_id,
                'trans_date': payment.pay_date,
                'ac_head': 'Refund (Non-Current Asset) (Dr.)',
                'branch': branch_name,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': payment.pay_amt,
                'trns_credit_amt': '0',
            })

    # Sort combined_data by 'trans_date' in descending order
    combined_data = sorted(
        combined_data, key=lambda x: x['trans_date'], reverse=True)

    return combined_data


# get clients transaction Details
def _reg_client_ledger_rows(reg_id, org_id, data_from_date, data_to_date):
    """Ledger rows of one registered client between two dates (inclusive), sorted by date.
    reg_id / org_id are strings (as they come from request.GET)."""
    reg_id = str(reg_id)
    org_id = str(org_id or '')
    data = []

    # Prefetch for manual_return_receive
    manu_return_receive_qs = manual_return_receive.objects.filter(
        transaction_date__range=(data_from_date, data_to_date),
        id_org=org_id,
        reg_id=reg_id,
        is_approved=True
    ).prefetch_related(
        # speed: branch + item + uom loaded in a few bulk queries (was 1 query per row before)
        'branch_id',
        Prefetch('manual_return_receivedtl_set',
                 queryset=manual_return_receivedtl.objects.prefetch_related('item_id__item_uom_id')),
    )

    # No need for manu_return_receivedtls = manual_return_receivedtl.objects.all()

    # Prefetch for local_purchases
    local_purchases_qs = local_purchase.objects.filter(
        transaction_date__range=(data_from_date, data_to_date),
        id_org=org_id,
        reg_id=reg_id,
        is_approved=True
    ).prefetch_related(
        # speed: branch + item + uom + return lines loaded in bulk (was 1 query per row before)
        'branch_id',
        Prefetch('local_purchasedtl_set',
                 queryset=local_purchasedtl.objects.prefetch_related('item_id__item_uom_id')),
        Prefetch('lp_id2lprdtl',
                 queryset=lp_return_details.objects.prefetch_related('item_id__item_uom_id')),
    )

    # No need for lpdata_details = local_purchasedtl.objects.all()
    # No need for lp_return_datadtls = lp_return_details.objects.all()

    # Filter credited opening transactions
    opening_credited = opening_balance.objects.filter(
        opb_date__range=(data_from_date, data_to_date),
        reg_id=int(reg_id),
        is_credited=True
    )
    if org_id and org_id.isdigit():
        opening_credited = opening_credited.filter(org_id=int(org_id))

    for open_cr in opening_credited:
        data.append({
            'trans_id': open_cr.opb_id,
            'trans_date': open_cr.opb_date,
            'ac_head': 'Opening Balance (Cr.)',
            'description': open_cr.descriptions,
            'op_debit_amt': '0',
            'op_credit_amt': open_cr.opb_amount,
            'trns_debit_amt': '0',
            'trns_credit_amt': '0',
            'is_purchase': '0',
        })

    # Filter debited opening transactions
    opening_debited = opening_balance.objects.filter(
        opb_date__range=(data_from_date, data_to_date),
        reg_id=int(reg_id),
        is_debited=True
    )
    if org_id and org_id.isdigit():
        opening_debited = opening_debited.filter(org_id=int(org_id))
    for open_deb in opening_debited:
        data.append({
            'trans_id': open_deb.opb_id,
            'trans_date': open_deb.opb_date,
            'ac_head': 'Opening Balance (Dr.)',
            'description': open_deb.descriptions,
            'op_debit_amt': open_deb.opb_amount,
            'op_credit_amt': '0',
            'trns_debit_amt': '0',
            'trns_credit_amt': '0',
            'is_purchase': '0',
        })

    # payments transections
    payments_details_qs = paymentsdtls.objects.filter(
        pay_date__range=(data_from_date, data_to_date),
        reg_id=int(reg_id),
        is_reg_client=True
    )
    if org_id and org_id.isdigit():
        payments_details_qs = payments_details_qs.filter(org_id=int(org_id))

    # items of the Local Purchase (LP) a payment was made against (LP invoice wise payment)
    pay_lp_ids = {p.lp_ref for p in payments_details_qs if getattr(p, 'lp_ref', None)}
    pay_lp_map = {}
    if pay_lp_ids:
        for lp_obj in local_purchase.objects.filter(lp_id__in=pay_lp_ids).select_related('branch_id').prefetch_related(
                'local_purchasedtl_set__item_id__item_uom_id'):
            pay_lp_map[lp_obj.lp_id] = {
                'branch': lp_obj.branch_id.branch_name if lp_obj.branch_id else '',
                'items': [{
                    'item_id': d.item_id.item_id if d.item_id else '',
                    'item_name': d.item_id.item_name if d.item_id else '',
                    'uom': d.item_id.item_uom_id.item_uom_name if d.item_id and d.item_id.item_uom_id else '',
                    'sales_rate': d.unit_price or 0,
                    'qty': d.lp_rec_qty or 0,
                    'dis_perc': d.dis_percentage or 0,
                } for d in lp_obj.local_purchasedtl_set.all()],
            }

    for paydtls in payments_details_qs:
        pay_row = {
            'trans_id': paydtls.pay_id,
            'trans_date': paydtls.pay_date,
            'ac_head': 'Payments (Dr.)',
            'description': paydtls.descriptions,
            'pay_mode': paydtls.pay_mode or '',
            'op_debit_amt': '0',
            'op_credit_amt': '0',
            'trns_debit_amt': paydtls.pay_amount,
            'trns_credit_amt': '0',
            'is_purchase': '0',
        }
        lp_info = pay_lp_map.get(getattr(paydtls, 'lp_ref', None))
        if lp_info:
            # LP no / invoice goes on the branch line (above the items) so Qty / Rate / Dis. stay in line
            desc = (paydtls.descriptions or '').strip()
            pay_row['branch'] = ' | '.join(x for x in (lp_info['branch'], desc) if x)
            pay_row['description'] = ''
            pay_row['details_data'] = lp_info['items']
        data.append(pay_row)

    # =========================== without invoice collection ===========================
    # without invoice collection transections
    woinvcoll_details = without_invoice_collection.objects.filter(
        coll_date__range=(data_from_date, data_to_date),
        reg_id=int(reg_id)
    )
    if org_id and org_id.isdigit():
        woinvcoll_details = woinvcoll_details.filter(org_id=int(org_id))
    for woinvcoll in woinvcoll_details:
        data.append({
            'trans_id': woinvcoll.wo_coll_id,
            'trans_date': woinvcoll.coll_date,
            'ac_head': 'Without Invoice Collections (Dr.)/(Cr.)',
            'description': woinvcoll.descriptions,
            'op_debit_amt': '0',
            'op_credit_amt': '0',
            'trns_debit_amt': '0',
            'trns_credit_amt': woinvcoll.collection_amt,
            'is_purchase': '0',
        })

    # =========================== Manual Return Received ===========================
    for returnRecdata in manu_return_receive_qs:
        # Reset grand total for each returnRecdata (invoice)
        grand_mrr_total = 0
        mrrrec_details = []
        branch_name = returnRecdata.branch_id.branch_name
        # manual return receive dtls (prefetched)
        mrr_details = returnRecdata.manual_return_receivedtl_set.all()

        for mrrdetail in mrr_details:
            mrrrec_details.append({
                'item_id': mrrdetail.item_id.item_id,
                'item_name': mrrdetail.item_id.item_name,
                'uom': mrrdetail.item_id.item_uom_id.item_uom_name,
                'sales_rate': mrrdetail.unit_price,
                'qty': mrrdetail.manu_ret_rec_qty,
                'dis_perc': mrrdetail.dis_percentage if mrrdetail.dis_percentage else 0,
            })

            # Calculate the total amount for the current row
            total_mrr_amount = mrrdetail.unit_price * mrrdetail.manu_ret_rec_qty

            # Calculate the discount for the current row
            dis_mrr_percent = mrrdetail.dis_percentage or 0
            total_mrr_dis_percent = dis_mrr_percent / 100
            total_mrr_dis_amt = total_mrr_amount * total_mrr_dis_percent

            # Calculate the total after discount for the current row
            row_mrr_totalAmount = total_mrr_amount - total_mrr_dis_amt

            # Add to the grand total for the current lp_data
            grand_mrr_total += row_mrr_totalAmount

        # Append invoice-wise data to the combined_data list
        if returnRecdata.is_credit and grand_mrr_total > 0:
            data.append({
                'trans_id': returnRecdata.manu_ret_rec_no,
                'trans_date': returnRecdata.transaction_date,
                'ac_head': 'Return Receive (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'pay_mode': '',
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': grand_mrr_total,
                'details_data': mrrrec_details,
                'is_purchase': '0',
            })
        else:
            data.append({
                'trans_id': returnRecdata.manu_ret_rec_no,
                'trans_date': returnRecdata.transaction_date,
                'ac_head': 'Return Receive (Non-Current Asset) (In Cash)',
                'branch': branch_name,
                'pay_mode': '',
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': grand_mrr_total,
                'trns_credit_amt': grand_mrr_total,
                'details_data': mrrrec_details,
                'is_purchase': '0',
            })
    # =========================== Manual Return Received End ===========================

    # =========================== Local Purchase ===========================
    for lp_data in local_purchases_qs:
        # Reset grand total for each lp_data (invoice)
        grand_lp_total = 0
        grand_lp_return_total = 0
        grand_lp_returntotal_can = 0
        pur_details = []
        pur_return_details = []
        pur_return_dtls_can = []

        branch_name = lp_data.branch_id.branch_name

        # Create a dict for quick lookup of lp_details by item_id
        lp_details_dict = {dtl.item_id_id: dtl for dtl in lp_data.local_purchasedtl_set.all()}

        # local purchase (prefetched)
        lp_details = lp_data.local_purchasedtl_set.all()

        for lpdetail in lp_details:
            pur_details.append({
                'item_id': lpdetail.item_id.item_id,
                'item_name': lpdetail.item_id.item_name,
                'uom': lpdetail.item_id.item_uom_id.item_uom_name,
                'sales_rate': lpdetail.unit_price,
                'qty': lpdetail.lp_rec_qty,
                'dis_perc': lpdetail.dis_percentage if lpdetail.dis_percentage else 0,
            })

            # Calculate the total amount for the current row
            total_amount = lpdetail.unit_price * lpdetail.lp_rec_qty

            # Calculate the discount for the current row
            dis_percent = lpdetail.dis_percentage or 0
            total_dis_percent = dis_percent / 100
            total_dis_amt = total_amount * total_dis_percent

            # Calculate the total after discount for the current row
            row_totalAmount = total_amount - total_dis_amt

            # Add to the grand total for the current lp_data
            grand_lp_total += row_totalAmount

        # Append invoice-wise data to the combined_data list
        if lp_data.is_credit and grand_lp_total > 0:
            data.append({
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'ac_head': 'Purchase (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'pay_mode': '',
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': grand_lp_total,
                'details_data': pur_details,
                'is_purchase': '1',
            })
        else:
            data.append({
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'ac_head': 'Purchase (Non-Current Asset) (In Cash)',
                'branch': branch_name,
                'pay_mode': '',
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': grand_lp_total,
                'trns_credit_amt': grand_lp_total,
                'details_data': pur_details,
                'is_purchase': '1',
            })

        # local purchase return (prefetched)
        lp_returndtls = [r for r in lp_data.lp_id2lprdtl.all() if r.is_returned]  # prefetched, no extra query

        lpreturnQty = 0

        for lpreturn in lp_returndtls:
            lpreturnQty = lpreturn.lp_return_qty or 0

            if lpreturnQty > 0:
                # Get corresponding local_purchasedtl from dict (no DB query)
                lp_dtl = lp_details_dict.get(lpreturn.item_id_id)
                if not lp_dtl:
                    continue  # Skip if no matching purchase detail found

                pur_return_details.append({
                    'item_id': lpreturn.item_id.item_id,
                    'item_name': lpreturn.item_id.item_name,
                    'uom': lpreturn.item_id.item_uom_id.item_uom_name,
                    'sales_rate': lp_dtl.unit_price,
                    'qty': lpreturnQty,
                    'dis_perc': lp_dtl.dis_percentage or 0,
                })

                # Calculate the total amount for the current row
                total_return_amt = lp_dtl.unit_price * lpreturnQty

                # Calculate the discount
                total_return_dis_amt = total_return_amt * \
                    ((lp_dtl.dis_percentage or 0) / 100)

                # Calculate the row total after discount
                row_return_totalAmount = total_return_amt - total_return_dis_amt

                # Add to the grand total
                grand_lp_return_total += row_return_totalAmount

        # Only add data if grand_lp_return_total is greater than 0
        if grand_lp_return_total > 0:
            entry = {
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'details_data': pur_return_details,
            }

            # Set ac_head and transaction amounts based on credit or cash
            if lp_data.is_credit:
                entry.update({
                    'ac_head': 'Purchase Return (Non-Current Asset) (Cr.)',
                    'branch': branch_name,
                    'pay_mode': '',
                    'trns_debit_amt': grand_lp_return_total,
                    'trns_credit_amt': '0',
                    'is_purchase': '1',
                })
            else:
                entry.update({
                    'ac_head': 'Purchase Return (Non-Current Asset) (In Cash)',
                    'branch': branch_name,
                    'pay_mode': '',
                    'trns_debit_amt': grand_lp_return_total,
                    'trns_credit_amt': grand_lp_return_total,
                    'is_purchase': '1',
                })

            # Append the entry to data
            data.append(entry)

        # local purchase return cancel (prefetched)
        lp_returndtls_cancel = [r for r in lp_data.lp_id2lprdtl.all() if r.is_canceled]  # prefetched, no extra query

        lpreturnQtyCancel = 0

        for lpreturnCancel in lp_returndtls_cancel:
            lpreturnQtyCancel = lpreturnCancel.is_cancel_qty or 0

            if lpreturnQtyCancel > 0:
                # Get corresponding local_purchasedtl from dict (no DB query)
                lp_dtlCancel = lp_details_dict.get(lpreturnCancel.item_id_id)
                if not lp_dtlCancel:
                    continue  # Skip if no matching purchase detail found

                pur_return_dtls_can.append({
                    'item_id': lpreturnCancel.item_id.item_id,
                    'item_name': lpreturnCancel.item_id.item_name,
                    'uom': lpreturnCancel.item_id.item_uom_id.item_uom_name,
                    'sales_rate': lp_dtlCancel.unit_price,
                    'qty': lpreturnQtyCancel,
                    'dis_perc': lp_dtlCancel.dis_percentage or 0,
                })

                # Calculate the total amount for the current row
                total_returnamt_cancel = lp_dtlCancel.unit_price * lpreturnQtyCancel

                # Calculate the discount
                total_return_disamt_cancel = total_returnamt_cancel * \
                    ((lp_dtlCancel.dis_percentage or 0) / 100)

                # Calculate the row total after discount
                row_return_totalAmount_cancel = total_returnamt_cancel - total_return_disamt_cancel

                # Add to the grand total
                grand_lp_returntotal_can += row_return_totalAmount_cancel

        # Only add data if grand_lp_returntotal_can is greater than 0
        if grand_lp_returntotal_can > 0:
            entry = {
                'trans_id': lp_data.lp_no,
                'trans_date': lp_data.transaction_date,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'details_data': pur_return_dtls_can,
            }

            # Set ac_head and transaction amounts based on credit or cash
            if lp_data.is_credit:
                entry.update({
                    'ac_head': 'Purchase Return Cancel (Cr.)',
                    'branch': branch_name,
                    'pay_mode': '',
                    'trns_debit_amt': '0',
                    'trns_credit_amt': grand_lp_returntotal_can,
                    'is_purchase': '1',
                })
            else:
                entry.update({
                    'ac_head': 'Purchase Return Cancel (In Cash)',
                    'branch': branch_name,
                    'pay_mode': '',
                    'trns_debit_amt': grand_lp_returntotal_can,
                    'trns_credit_amt': grand_lp_returntotal_can,
                    'is_purchase': '1',
                })

            # Append the entry to data
            data.append(entry)
    # =========================== Local Purchase end ===========================

    # Fetching invoice_list based on reg_id with prefetch
    invoice_datas_qs = invoice_list.objects.filter(
        invoice_date__range=(data_from_date, data_to_date),
        reg_id=int(reg_id)
    )
    if org_id and org_id.isdigit():
        invoice_datas_qs = invoice_datas_qs.filter(org_id=int(org_id))

    invoice_datas_qs = invoice_datas_qs.prefetch_related(
        # speed: branch + item + uom loaded in bulk (was 2-3 queries per invoice line before)
        'branch_id',
        Prefetch('invoicedtl_list_set',
                 queryset=invoicedtl_list.objects.prefetch_related('item_id__item_uom_id'),
                 to_attr='sales_details'),
        Prefetch('rent_others_exps_set', queryset=rent_others_exps.objects.filter(is_buyer=True), to_attr='other_expenses')
    )

    payment_details_qs = payment_list.objects.filter(
        pay_date__range=(data_from_date, data_to_date),
        inv_id__reg_id=int(reg_id)
    )
    if org_id and org_id.isdigit():
        payment_details_qs = payment_details_qs.filter(inv_id__org_id=int(org_id))
    # speed: invoice + branch of every payment loaded in bulk (was 2 queries per payment before)
    payment_details_qs = payment_details_qs.prefetch_related('inv_id__branch_id')

    for invoice in invoice_datas_qs:
        # Use prefetched data
        sales_details = invoice.sales_details
        other_expense = invoice.other_expenses

        branch_name = invoice.branch_id.branch_name

        # Initialize totals
        grand_sale_amt = 0
        grand_total_dis = 0
        grand_total_gross_dis = 0
        grand_vat_tax = 0
        grand_cancel_amt = 0
        tot_buyer_carryin_cost = 0
        grand_total_net_bill = 0
        grand_total_can_net_bill = 0
        grand_total_can_dis = 0
        grand_total_can_gross_dis = 0
        grand_can_vat_tax = 0

        # Calculate other expenses
        for other_exp in other_expense:
            tot_buyer_carryin_cost += other_exp.other_exps_amt

        # Collect unique item_ids and their names
        details_data = []
        cancel_details = []
        actual_amt = 0
        actual_can_amt = 0
        total_dis = 0
        total_can_dis = 0

        for sales in sales_details:
            # sales percentance
            actual_amt += sales.qty * sales.sales_rate
            total_dis += sales.item_w_dis + sales.gross_dis
            dis_percentance = (
                total_dis / actual_amt * 100) if actual_amt != 0 else 0

            # cancel percentance
            actual_can_amt += sales.is_cancel_qty * sales.sales_rate
            total_can_dis += ((sales.item_w_dis / sales.qty) * sales.is_cancel_qty) + (
                (sales.gross_dis / sales.qty) * sales.is_cancel_qty)
            dis_can_percentance = (
                total_can_dis / actual_can_amt * 100) if actual_can_amt != 0 else 0

            # Update unique item count
            details_data.append({
                'item_id': sales.item_id.item_id,
                'item_name': sales.item_id.item_name,
                'sales_rate': sales.sales_rate,
                'qty': sales.qty,
                'uom': sales.item_id.item_uom_id.item_uom_name,
                'dis_perc': dis_percentance or 0,
            })

            if sales.is_cancel_qty > 0:
                cancel_details.append({
                    'item_id': sales.item_id.item_id,
                    'item_name': sales.item_id.item_name,
                    'sales_rate': sales.sales_rate,
                    'qty': sales.is_cancel_qty,
                    'uom': sales.item_id.item_uom_id.item_uom_name,
                    'dis_perc': dis_can_percentance or 0,
                })

            # sales
            # Calculate sale amount
            grand_sale_amt += sales.qty * sales.sales_rate

            # Calculate item-wise discount
            grand_total_dis += sales.item_w_dis

            # Calculate total gross discount
            grand_total_gross_dis += sales.gross_dis

            # Calculate total VAT tax
            grand_vat_tax += sales.gross_vat_tax

            # cancel
            # Calculate total cancel amount
            grand_cancel_amt += sales.sales_rate * sales.is_cancel_qty

            # Calculate item-wise cancel discount
            grand_total_can_dis += (sales.item_w_dis /
                                    sales.qty) * sales.is_cancel_qty

            # Calculate total cancel gross discount
            grand_total_can_gross_dis += (sales.gross_dis /
                                          sales.qty) * sales.is_cancel_qty

            # Calculate total cancel VAT tax
            grand_can_vat_tax += (sales.gross_vat_tax /
                                  sales.qty) * sales.is_cancel_qty

        # Count total unique items for this invoice
        item_count = len(sales_details)

        # Calculate total net bill for this invoice
        total_net_bill = (
            (grand_sale_amt + grand_vat_tax + tot_buyer_carryin_cost) -
            (grand_total_dis + grand_total_gross_dis)
        )
        grand_total_net_bill = round(total_net_bill, 2)

        # Calculate total cancel net bill for this invoice
        total_can_net_bill = (
            (grand_cancel_amt + grand_can_vat_tax) -
            (grand_total_can_dis + grand_total_can_gross_dis)
        )
        grand_total_can_net_bill = round(total_can_net_bill, 2)

        data.append({
            'trans_id': invoice.inv_id,
            'trans_date': invoice.invoice_date,
            'item_count': item_count,
            'ac_head': 'Sales (Non-Current Asset) (Dr.)',
            'branch': branch_name,
            'pay_mode': '',
            'op_debit_amt': '0',
            'op_credit_amt': '0',
            'trns_debit_amt': grand_total_net_bill,
            'trns_credit_amt': '0',
            'details_data': details_data,
            'carrying_head': 'Carrying + Lifting  Cost',
            'carrying_cost': tot_buyer_carryin_cost,
            'is_purchase': '0',
        })

        if grand_total_can_net_bill > 0:
            data.append({
                'trans_id': invoice.inv_id,
                'trans_date': invoice.invoice_date,
                'item_count': item_count,
                'ac_head': 'Sales Return (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'pay_mode': '',
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': grand_total_can_net_bill,
                'details_data': cancel_details,
                'is_purchase': '0',
            })

    # Append payment details
    for payment in payment_details_qs:
        branch_name = payment.inv_id.branch_id.branch_name if payment.inv_id and payment.inv_id.branch_id else ''
        if payment.collection_mode == "1":
            data.append({
                'trans_id': payment.inv_id.inv_id,
                'trans_date': payment.pay_date,
                'ac_head': 'Collection (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'pay_mode': payment.pay_mode,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': payment.pay_amt,
                'is_purchase': '0',
            })

        elif payment.collection_mode == "2":
            data.append({
                'trans_id': payment.inv_id.inv_id,
                'trans_date': payment.pay_date,
                'ac_head': 'Due Collection (Non-Current Asset) (Cr.)',
                'branch': branch_name,
                'pay_mode': payment.pay_mode,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': '0',
                'trns_credit_amt': payment.pay_amt,
                'is_purchase': '0',
            })

        elif payment.collection_mode == "3":
            data.append({
                'trans_id': payment.inv_id.inv_id,
                'trans_date': payment.pay_date,
                'ac_head': 'Refund (Non-Current Asset) (Dr.)',
                'branch': branch_name,
                'pay_mode': payment.pay_mode,
                'op_debit_amt': '0',
                'op_credit_amt': '0',
                'trns_debit_amt': payment.pay_amt,
                'trns_credit_amt': '0',
                'is_purchase': '0',
            })

    data = sorted(data, key=lambda x: str(x['trans_date'] or ''))
    return data


def _reg_row_net(r):
    """Dr - Cr of one ledger row (opening + transaction columns)."""
    def f(v):
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0
    return f(r.get('op_debit_amt')) + f(r.get('trns_debit_amt')) - f(r.get('op_credit_amt')) - f(r.get('trns_credit_amt'))


@login_required()
def getClientsTransactionsDetailsAPI(request):
    try:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            reg_id = request.GET.get('reg_id')
            org_id = request.GET.get('org_id') or ''
            from_date = (request.GET.get('from_date') or '').strip()
            to_date = (request.GET.get('to_date') or '').strip()

            if not reg_id or not reg_id.isdigit():
                return JsonResponse({'error': 'Invalid or missing reg_id'}, status=400)

            try:
                data_from_date = datetime.strptime(from_date, '%Y-%m-%d').date() if from_date else date(1900, 1, 1)
                data_to_date = datetime.strptime(to_date, '%Y-%m-%d').date() if to_date else date.today()
            except ValueError:
                return JsonResponse({'error': 'Invalid date format, use YYYY-MM-DD'}, status=400)
            if data_from_date > data_to_date:
                data_from_date, data_to_date = data_to_date, data_from_date

            data = _reg_client_ledger_rows(reg_id, org_id, data_from_date, data_to_date)

            # ledger=1 : running statement (Opening Balance b/f before From date, running balance per row, period summary)
            if request.GET.get('ledger') == '1':
                opening = 0.0
                if data_from_date > date(1900, 1, 1):
                    for r in _reg_client_ledger_rows(reg_id, org_id, date(1900, 1, 1), data_from_date - timedelta(days=1)):
                        opening += _reg_row_net(r)
                bal = opening
                total_dr = total_cr = 0.0
                for r in data:
                    r['opening_bal'] = round(bal, 2)
                    net = _reg_row_net(r)
                    bal += net
                    r['closing_bal'] = round(bal, 2)
                    for k_dr in ('op_debit_amt', 'trns_debit_amt'):
                        try: total_dr += float(r.get(k_dr) or 0)
                        except (TypeError, ValueError): pass
                    for k_cr in ('op_credit_amt', 'trns_credit_amt'):
                        try: total_cr += float(r.get(k_cr) or 0)
                        except (TypeError, ValueError): pass
                # all-time balance till today (same calculation as the rows, so it always matches Closing when To = today)
                current = 0.0
                for r in _reg_client_ledger_rows(reg_id, org_id, date(1900, 1, 1), max(date.today(), data_to_date)):
                    current += _reg_row_net(r)
                return JsonResponse({
                    'current_balance': round(current, 2),
                    'from_date': from_date,
                    'to_date': data_to_date.strftime('%Y-%m-%d'),
                    'opening_balance': round(opening, 2),
                    'total_debit': round(total_dr, 2),
                    'total_credit': round(total_cr, 2),
                    'closing_balance': round(bal, 2),
                    'rows': data,
                })

            return JsonResponse(data, safe=False)

        return JsonResponse({'error': 'Invalid request'}, status=400)

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# registration client get summary total due balance
# Fast version: one query per table for ALL reg_ids together (the old code ran several queries per
# client, per invoice and per local purchase). Amount rules are exactly the same as before.
@login_required()
def getsummaryDueBalanceOfRegClientsAPI(request):
    if request.method != "POST":
        return JsonResponse({'error': 'Invalid request method'}, status=400)

    body = json.loads(request.body)
    org_id = body.get('org_id')
    reg_ids = body.get('reg_id', [])

    if not org_id or not str(org_id).isdigit():
        return JsonResponse({'error': 'Invalid org_id'}, status=400)
    org_id_int = int(org_id)

    if not isinstance(reg_ids, (list, tuple)):
        reg_ids = [reg_ids]
    keys = {}  # reg_id int -> original key(s) as sent
    for r in reg_ids:
        try:
            keys.setdefault(int(r), []).append(str(r))
        except (ValueError, TypeError):
            continue
    ids = list(keys.keys())
    dr = defaultdict(float)
    cr = defaultdict(float)

    if ids:
        # 1-2. Opening Balance (Dr. / Cr.)
        for row in opening_balance.objects.filter(reg_id__in=ids, org_id=org_id_int, is_debited=True) \
                .values('reg_id').annotate(s=Sum('opb_amount')):
            dr[row['reg_id']] += row['s'] or 0.0
        for row in opening_balance.objects.filter(reg_id__in=ids, org_id=org_id_int, is_credited=True) \
                .values('reg_id').annotate(s=Sum('opb_amount')):
            cr[row['reg_id']] += row['s'] or 0.0

        # 3. Payments (Dr.)
        for row in paymentsdtls.objects.filter(reg_id__in=ids, is_reg_client=True, org_id=org_id_int) \
                .values('reg_id').annotate(s=Sum('pay_amount')):
            dr[row['reg_id']] += row['s'] or 0.0

        # 4. Without Invoice Collection (Cr.)
        for row in without_invoice_collection.objects.filter(reg_id__in=ids, org_id=org_id_int) \
                .values('reg_id').annotate(s=Sum('collection_amt')):
            cr[row['reg_id']] += row['s'] or 0.0

        # 5. Manual Return Receive
        mrr_head = {m['manu_ret_rec_id']: m for m in manual_return_receive.objects.filter(
            id_org=org_id_int, reg_id__in=ids, is_approved=True).values('manu_ret_rec_id', 'reg_id', 'is_credit')}
        mrr_tot = defaultdict(float)
        if mrr_head:
            for d in manual_return_receivedtl.objects.filter(manu_ret_rec_id__in=list(mrr_head.keys())) \
                    .values('manu_ret_rec_id', 'unit_price', 'manu_ret_rec_qty', 'dis_percentage').order_by('pk'):
                total_amt = d['unit_price'] * d['manu_ret_rec_qty']
                mrr_tot[d['manu_ret_rec_id']] += total_amt - total_amt * (d['dis_percentage'] or 0) / 100
        for mid, m in mrr_head.items():
            g = mrr_tot.get(mid, 0.0)
            if m['is_credit'] and g > 0:
                cr[m['reg_id']] += g
            else:
                dr[m['reg_id']] += g
                cr[m['reg_id']] += g

        # 6. Local Purchase + Return + Return Cancel
        lp_head = {l['lp_id']: l for l in local_purchase.objects.filter(
            id_org=org_id_int, reg_id__in=ids, is_approved=True).values('lp_id', 'reg_id', 'is_credit')}
        if lp_head:
            lp_ids = list(lp_head.keys())
            lp_tot = defaultdict(float)
            first_dtl = {}  # (lp_id, item_id) -> first purchase line (same as .filter(item_id=..).first())
            for d in local_purchasedtl.objects.filter(lp_id__in=lp_ids) \
                    .values('lp_id', 'item_id', 'unit_price', 'lp_rec_qty', 'dis_percentage').order_by('pk'):
                total_amt = d['unit_price'] * d['lp_rec_qty']
                lp_tot[d['lp_id']] += total_amt - total_amt * (d['dis_percentage'] or 0) / 100
                first_dtl.setdefault((d['lp_id'], d['item_id']), d)
            ret_tot = defaultdict(float)
            can_tot = defaultdict(float)
            for r in lp_return_details.objects.filter(lp_id__in=lp_ids) \
                    .values('lp_id', 'item_id', 'is_returned', 'lp_return_qty', 'is_canceled', 'is_cancel_qty').order_by('pk'):
                pur = first_dtl.get((r['lp_id'], r['item_id']))
                if not pur:
                    continue
                if r['is_returned'] and (r['lp_return_qty'] or 0) > 0:
                    t = pur['unit_price'] * (r['lp_return_qty'] or 0)
                    ret_tot[r['lp_id']] += t - t * (pur['dis_percentage'] or 0) / 100
                if r['is_canceled'] and (r['is_cancel_qty'] or 0) > 0:
                    t = pur['unit_price'] * (r['is_cancel_qty'] or 0)
                    can_tot[r['lp_id']] += t - t * (pur['dis_percentage'] or 0) / 100
            for lid, l in lp_head.items():
                rid = l['reg_id']
                g = lp_tot.get(lid, 0.0)
                if l['is_credit'] and g > 0:
                    cr[rid] += g
                else:
                    dr[rid] += g
                    cr[rid] += g
                g = ret_tot.get(lid, 0.0)
                if g > 0:
                    dr[rid] += g
                    if not l['is_credit']:
                        cr[rid] += g
                g = can_tot.get(lid, 0.0)
                if g > 0:
                    cr[rid] += g
                    if not l['is_credit']:
                        dr[rid] += g

        # 7. Invoices - Sales (Dr.) + Sales Return (Cr.)
        inv_reg = dict(invoice_list.objects.filter(org_id=org_id_int, reg_id__in=ids).values_list('inv_id', 'reg_id'))
        if inv_reg:
            inv_ids = list(inv_reg.keys())
            cost = defaultdict(float)
            for row in rent_others_exps.objects.filter(inv_id__in=inv_ids, is_buyer=True) \
                    .values('inv_id', 'other_exps_amt').order_by('pk'):
                cost[row['inv_id']] += row['other_exps_amt']
            agg = {}
            for d in invoicedtl_list.objects.filter(inv_id__in=inv_ids).values(
                    'inv_id', 'sales_rate', 'qty', 'item_w_dis', 'gross_dis', 'gross_vat_tax', 'is_cancel_qty').order_by('pk'):
                a = agg.setdefault(d['inv_id'], [0.0] * 8)
                q = d['qty']
                a[0] += d['sales_rate'] * q
                a[4] += d['sales_rate'] * d['is_cancel_qty']
                if q > 0:
                    a[1] += (d['item_w_dis'] / q) * q
                    a[2] += (d['gross_dis'] / q) * q
                    a[3] += (d['gross_vat_tax'] / q) * q
                    a[5] += (d['item_w_dis'] / q) * d['is_cancel_qty']
                    a[6] += (d['gross_dis'] / q) * d['is_cancel_qty']
                    a[7] += (d['gross_vat_tax'] / q) * d['is_cancel_qty']
            for iid, rid in inv_reg.items():
                a = agg.get(iid, [0.0] * 8)
                net_bill = round((a[0] + a[3] + cost.get(iid, 0.0)) - round(a[1] + a[2], 2), 2)
                dr[rid] += net_bill
                can_net = round((a[4] + a[7]) - round(a[5] + a[6], 2), 2)
                if can_net > 0:
                    cr[rid] += can_net

        # 8. Payments from payment_list
        for row in payment_list.objects.filter(inv_id__org_id=org_id_int, inv_id__reg_id__in=ids,
                                               collection_mode__in=['1', '2', '3']) \
                .values('inv_id__reg_id', 'collection_mode').annotate(s=Sum('pay_amt')):
            if row['collection_mode'] == '3':
                dr[row['inv_id__reg_id']] += row['s'] or 0.0
            else:
                cr[row['inv_id__reg_id']] += row['s'] or 0.0

    result = {}
    for rid, ks in keys.items():
        total_debit = round(dr.get(rid, 0.0), 2)
        total_credit = round(cr.get(rid, 0.0), 2)
        for k in ks:
            result[k] = {
                "total_debit": total_debit,
                "total_credit": total_credit,
                "balance": round(total_debit - total_credit, 2),
            }

    return JsonResponse({"balances": result})


@login_required()
def getDueReportRegClientsManagerAPI(request):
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
        org_id = request.POST.get('org_id')
        reg_id = request.POST.get('reg_id')

        # Fetch the organization and branch details
        organization = organizationlst.objects.filter(org_id=org_id).first()
        reg_instance = in_registrations.objects.filter(reg_id=reg_id).first()
        branches = branchslist.objects.filter(org_id=organization, is_active=True)
        first_branch = branches.first()

        # Query data from your models with prefetch_related for optimization
        invoices = invoice_list.objects.filter(
            org_id=org_id, 
            reg_id=reg_instance
        ).prefetch_related(
            Prefetch(
                'invoicedtl_list_set', 
                queryset=invoicedtl_list.objects.select_related('item_id', 'item_uom_id'), 
                to_attr='details'
            ),
            Prefetch(
                'payment_list_set', 
                queryset=payment_list.objects.all(), 
                to_attr='payments'
            ),
            Prefetch(
                'rent_others_exps_set', 
                queryset=rent_others_exps.objects.filter(is_buyer=True), 
                to_attr='cost_buyer'
            )
        )

        for invoice in invoices:
            details = invoice.details
            payments = invoice.payments
            cost_buyer = invoice.cost_buyer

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
                    'item_id': invdtl.item_id.item_id,
                    'item_name': invdtl.item_id.item_name,
                    'sales_rate': invdtl.sales_rate,
                    'qty': invdtl.qty,
                    'uom': invdtl.item_id.item_uom_id.item_uom_name,
                })

            for buyer in cost_buyer:
                cost_amt = buyer.other_exps_amt
                total_cost_amt += cost_amt

            # Item rate over invoice items
            item_total = sum(detail.sales_rate * detail.qty for detail in details)
            total_sales += item_total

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
                    'invoice': invoice.inv_id,
                    'invoice_date': invoice.invoice_date,
                    'customer_name': invoice.customer_name,
                    'gender': invoice.gender,
                    'mobile_number': invoice.mobile_number,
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
                

        # ---- Other (non-invoice) transactions: Opening Balance, Payments, Without Invoice Collection,
        # Return Receive, Local Purchase / Return / Return Cancel. Same rows as the Ledger Details report.
        INVOICE_HEADS = {
            'Sales (Non-Current Asset) (Dr.)', 'Sales Return (Non-Current Asset) (Cr.)',
            'Collection (Non-Current Asset) (Cr.)', 'Due Collection (Non-Current Asset) (Cr.)',
            'Refund (Non-Current Asset) (Dr.)',
        }
        other_data = []
        other_total_dr = other_total_cr = 0.0
        if reg_id and str(reg_id).isdigit():
            for r in _reg_client_ledger_rows(str(reg_id), str(org_id or ''), date(1900, 1, 1), date(2999, 12, 31)):
                if r.get('ac_head') in INVOICE_HEADS:
                    continue
                try:
                    dr = float(r.get('op_debit_amt') or 0) + float(r.get('trns_debit_amt') or 0)
                    cr = float(r.get('op_credit_amt') or 0) + float(r.get('trns_credit_amt') or 0)
                except (TypeError, ValueError):
                    continue
                other_total_dr += dr
                other_total_cr += cr
                other_data.append({
                    'trans_date': r.get('trans_date'),
                    'trans_id': r.get('trans_id'),
                    'ac_head': r.get('ac_head'),
                    'branch': r.get('branch') or '',
                    'description': r.get('description') or '',
                    'pay_mode': r.get('pay_mode') or '',
                    'details_data': r.get('details_data') or [],
                    'debit': round(dr, 2),
                    'credit': round(cr, 2),
                })
        other_net = round(other_total_dr - other_total_cr, 2)

        data = {
            'combined_data': combined_data,
            'all_total_sales': all_total_sales,
            'other_data': other_data,
            'other_total_dr': round(other_total_dr, 2),
            'other_total_cr': round(other_total_cr, 2),
            'other_net': other_net,
            'final_balance': round(grand_total_dues + other_net, 2),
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
            # org and branch info
            'org_name': organization.org_name if organization else '',
            'org_address': organization.address if organization else '',
            'org_email': organization.email if organization else '',
            'org_website': organization.website if organization else '',
            'org_hotline': organization.hotline if organization else '',
            'org_fax': organization.fax if organization else '',
            'branch_name': first_branch.branch_name if first_branch else '',
            'branch_address': first_branch.address if first_branch else '',
        }

        return JsonResponse(data)

    else:
        return JsonResponse({'error': 'Invalid request'}, status=400)


# ====================================xxxx Registered Customer Comparison Report xxxx====================================
# Pick a registered customer + date range -> Sales, Sales Cancel, Local Purchase, Local Purchase Return
# side by side. Amount rules are the same as the ledger summary (getClientsTransactionsSummaryAPI).
def _cmp_parse_date(value, fallback):
    try:
        return datetime.strptime(value, '%Y-%m-%d').date() if value else fallback
    except (TypeError, ValueError):
        return fallback


@login_required()
def regClientComparisonReportAPI(request):
    user = request.user
    today = date.today()

    reg_id = (request.GET.get('reg_id') or '').strip()
    from_date = _cmp_parse_date(request.GET.get('from_date'), today.replace(day=1))
    to_date = _cmp_parse_date(request.GET.get('to_date'), today)
    if from_date > to_date:
        from_date, to_date = to_date, from_date

    # user.org_id can be an FK object or a plain id; normalise to the id
    user_org = getattr(user, 'org_id', None)
    user_org_id = getattr(user_org, 'pk', user_org)
    org_id = request.GET.get('org_id') or (user_org_id or '')

    reg_data = None
    if reg_id.isdigit():
        reg_data = in_registrations.objects.filter(reg_id=int(reg_id)).select_related('org_id').first()
        if reg_data and reg_data.org_id_id:
            org_id = reg_data.org_id_id
        # non-superuser can only see customers of own organization
        if reg_data and not user.is_superuser and user_org_id and str(reg_data.org_id_id) != str(user_org_id):
            reg_data = None

    org = organizationlst.objects.filter(org_id=org_id).first() if str(org_id).isdigit() else None

    rows = []
    totals = {'sales': 0.0, 'sales_cancel': 0.0, 'lp': 0.0, 'lp_return': 0.0}
    counts = {'sales': 0, 'sales_cancel': 0, 'lp': 0, 'lp_return': 0}

    if reg_data:
        # ---------------- Sales & Sales Cancel ----------------
        invoices = invoice_list.objects.filter(
            reg_id=reg_data, invoice_date__range=(from_date, to_date)
        ).select_related('branch_id').prefetch_related(
            Prefetch('invoicedtl_list_set', queryset=invoicedtl_list.objects.select_related('item_id__item_uom_id')),
            Prefetch('rent_others_exps_set', queryset=rent_others_exps.objects.filter(is_buyer=True), to_attr='cost_buyers')
        ).order_by('invoice_date', 'inv_id')

        for inv in invoices:
            sale_amt = 0.0
            cancel_amt = 0.0
            sale_items = []
            cancel_items = []
            for d in inv.invoicedtl_list_set.all():
                qty = d.qty or 0
                can_qty = d.is_cancel_qty or 0
                rate = d.sales_rate or 0
                if qty:
                    per_dis = ((d.item_w_dis or 0) + (d.gross_dis or 0)) / qty
                    per_vat = (d.gross_vat_tax or 0) / qty
                else:
                    per_dis = per_vat = 0
                sale_amt += (rate * qty) + (per_vat * qty) - (per_dis * qty)
                item_name = d.item_id.item_name if d.item_id else (d.item_name or '')
                uom = d.item_id.item_uom_id.item_uom_name if d.item_id and d.item_id.item_uom_id else ''
                dis_perc = round(per_dis / rate * 100, 2) if rate else 0
                sale_items.append({'name': item_name, 'qty': qty, 'uom': uom, 'rate': rate, 'dis': dis_perc})
                if can_qty > 0:
                    cancel_items.append({'name': item_name, 'qty': can_qty, 'uom': uom, 'rate': rate, 'dis': dis_perc})
                cancel_amt += (rate * can_qty) + (per_vat * can_qty) - (per_dis * can_qty)
            carrying = round(sum((c.other_exps_amt or 0) for c in inv.cost_buyers), 2)
            sale_amt += carrying
            sale_amt = round(sale_amt, 2)
            cancel_amt = round(cancel_amt, 2)
            branch_name = inv.branch_id.branch_name if inv.branch_id else ''

            rows.append({'date': inv.invoice_date, 'doc_no': inv.inv_no or inv.inv_id, 'type': 'Sales',
                         'branch': branch_name, 'amount': sale_amt, 'side': 'sales', 'pay_mode': 'N/A',
                         'items': sale_items, 'carrying': carrying})
            totals['sales'] += sale_amt
            counts['sales'] += 1
            if cancel_amt > 0:
                rows.append({'date': inv.invoice_date, 'doc_no': inv.inv_no or inv.inv_id, 'type': 'Sales Cancel',
                             'branch': branch_name, 'amount': cancel_amt, 'side': 'sales', 'pay_mode': 'N/A',
                             'items': cancel_items})
                totals['sales_cancel'] += cancel_amt
                counts['sales_cancel'] += 1

        # ---------------- Local Purchase (from this customer) ----------------
        all_lps = local_purchase.objects.filter(
            reg_id=reg_data, is_approved=True
        ).select_related('branch_id').prefetch_related(
            Prefetch('local_purchasedtl_set', queryset=local_purchasedtl.objects.select_related('item_id__item_uom_id')))

        for lp in all_lps.filter(
            Q(transaction_date__range=(from_date, to_date)) |
            Q(transaction_date__isnull=True, ss_created_on__date__range=(from_date, to_date))
        ):
            lp_amt = 0.0
            lp_items = []
            for d in lp.local_purchasedtl_set.all():
                gross = (d.unit_price or 0) * (d.lp_rec_qty or 0)
                lp_amt += gross - gross * ((d.dis_percentage or 0) / 100)
                lp_items.append({'name': d.item_id.item_name if d.item_id else '', 'qty': d.lp_rec_qty or 0,
                                 'uom': d.item_id.item_uom_id.item_uom_name if d.item_id and d.item_id.item_uom_id else '',
                                 'rate': d.unit_price or 0, 'dis': d.dis_percentage or 0})
            lp_amt = round(lp_amt, 2)
            if lp_amt == 0:
                continue
            rows.append({'date': lp.transaction_date or lp.ss_created_on.date(), 'doc_no': lp.lp_no,
                         'type': 'Local Purchase', 'branch': lp.branch_id.branch_name if lp.branch_id else '',
                         'amount': lp_amt, 'side': 'purchase', 'items': lp_items,
                         'pay_mode': 'Credit' if lp.is_credit else 'Cash'})
            totals['lp'] += lp_amt
            counts['lp'] += 1

        # ---------------- Local Purchase Return (net of return cancel) ----------------
        # Return rows carry no price, so price/discount comes from the purchase line of the same item.
        lp_map = {lp.lp_id: lp for lp in all_lps}
        returns = lp_return_details.objects.filter(
            lp_id__in=list(lp_map.keys()), ss_created_on__date__range=(from_date, to_date)
        ).filter(Q(is_returned=True) | Q(is_canceled=True)).select_related('item_id__item_uom_id').order_by('ss_created_on')

        ret_by_doc = {}
        for r in returns:
            lp = lp_map.get(r.lp_id_id)
            if not lp:
                continue
            dtl = next((d for d in lp.local_purchasedtl_set.all() if d.item_id_id == r.item_id_id), None)
            if not dtl:
                continue
            qty = (r.lp_return_qty or 0) if r.is_returned else -(r.is_cancel_qty or 0)
            gross = (dtl.unit_price or 0) * qty
            amt = gross - gross * ((dtl.dis_percentage or 0) / 100)
            ret_date = r.ss_created_on.date()
            key = (lp.lp_id, ret_date)
            if key not in ret_by_doc:
                ret_by_doc[key] = {'date': ret_date, 'doc_no': lp.lp_no, 'type': 'Local Purchase Return',
                                   'branch': lp.branch_id.branch_name if lp.branch_id else '',
                                   'amount': 0.0, 'side': 'purchase', 'items': [],
                                   'pay_mode': 'Credit' if lp.is_credit else 'Cash'}
            ret_by_doc[key]['amount'] += amt
            ret_by_doc[key]['items'].append({
                'name': (r.item_id.item_name if r.item_id else '') + ('' if r.is_returned else ' (Return Cancel)'),
                'qty': qty, 'uom': r.item_id.item_uom_id.item_uom_name if r.item_id and r.item_id.item_uom_id else '',
                'rate': dtl.unit_price or 0, 'dis': dtl.dis_percentage or 0})

        for item in ret_by_doc.values():
            item['amount'] = round(item['amount'], 2)
            if item['amount'] == 0:
                continue
            rows.append(item)
            totals['lp_return'] += item['amount']
            counts['lp_return'] += 1

        rows.sort(key=lambda x: (x['date'], str(x['doc_no'])))
        # rowspan for the item-wise details table (one table row per item, + carrying line)
        for r in rows:
            r['span'] = max(len(r.get('items') or []) + (1 if r.get('carrying') else 0), 1)

    totals = {k: round(v, 2) for k, v in totals.items()}
    net_sales = round(totals['sales'] - totals['sales_cancel'], 2)
    net_purchase = round(totals['lp'] - totals['lp_return'], 2)
    _ns, _np = max(net_sales, 0), max(net_purchase, 0)
    sales_share = round(_ns / (_ns + _np) * 100) if (_ns + _np) else 0
    purchase_share = (100 - sales_share) if (_ns + _np) else 0

    context = {
        'org': org,
        'org_id': org.org_id if org else '',
        'reg_data': reg_data,
        'from_date': from_date.strftime('%Y-%m-%d'),
        'to_date': to_date.strftime('%Y-%m-%d'),
        'rows': rows,
        'totals': totals,
        'counts': counts,
        'net_sales': net_sales,
        'net_purchase': net_purchase,
        'difference': round(net_sales - net_purchase, 2),
        'sales_share': sales_share,
        'purchase_share': purchase_share,
        'searched': bool(reg_data),
    }
    # je user print korche tar digital signature ("Prepared By" er upore dekhabe)
    try:
        from user_setup.signature import _sign_of
        my_sign = _sign_of(user)
    except Exception:
        my_sign = ''

    context['my_sign'] = my_sign
    return render(request, 'reg_client_reports/reg_client_comparison_report.html', context)
