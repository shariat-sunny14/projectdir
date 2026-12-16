import sys
import json
from PIL import Image
from io import BytesIO
from django.db.models import Q
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core import serializers
from datetime import datetime
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db import transaction
from user_setup.models import lookup_values
from organizations.models import branchslist, organizationlst
from user_setup.models import lookup_values
from . models import bank_lists
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required()
def bankSetupManagerAPI(request):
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

    op_stockData = {
        'org_list': org_list,
    }
    return render(request, 'bank_setup/banks_setup.html', op_stockData)


# add banks modal
@login_required()
def addBankSetupManageAPI(request):

    # Assuming 'country' is a variable representing a lookup code or value
    country_name = 'country'
    division_name = 'division'
    district_name = 'district'
    upazila_name = 'upazila'
    bank_branch_name = 'bank_branch'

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

    countries = lookup_values.objects.filter(identify_code=country_name).all()
    divisions = lookup_values.objects.filter(identify_code=division_name).all()
    districts = lookup_values.objects.filter(identify_code=district_name).all()
    upazilas = lookup_values.objects.filter(identify_code=upazila_name).all()
    bankBranch = lookup_values.objects.filter(identify_code=bank_branch_name).all()

    context = {
        'org_list': org_list,
        'countries': countries,
        'divisions': divisions,
        'districts': districts,
        'upazilas': upazilas,
        'bankBranch': bankBranch,
    }
    return render(request, 'bank_setup/add_banks.html', context)

# edit bank modal
@login_required()
def editBankSetupManageAPI(request):

    # Assuming 'country' is a variable representing a lookup code or value
    country_name = 'country'
    division_name = 'division'
    district_name = 'district'
    upazila_name = 'upazila'
    bank_branch_name = 'bank_branch'

    countries = lookup_values.objects.filter(identify_code=country_name).all()
    divisions = lookup_values.objects.filter(identify_code=division_name).all()
    districts = lookup_values.objects.filter(identify_code=district_name).all()
    upazilas = lookup_values.objects.filter(identify_code=upazila_name).all()
    bankBranch = lookup_values.objects.filter(identify_code=bank_branch_name).all()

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
        
        bank_data = {}
    if request.method == 'GET':
        data = request.GET
        bank_id = ''
        if 'bank_id' in data:
            bank_id = data['bank_id']
        if bank_id.isnumeric() and int(bank_id) > 0:
            bank_data = bank_lists.objects.filter(bank_id=bank_id).first()

    context = {
        'bank_data': bank_data,
        'org_list': org_list,
        'countries': countries,
        'divisions': divisions,
        'districts': districts,
        'upazilas': upazilas,
        'bankBranch': bankBranch,
    }
    return render(request, 'bank_setup/edit_banks.html', context)

# banks add/update view
@login_required()
def addUpdateBankSetupAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    bank_id = data.get('bank_id')
    org_id = data.get('org_id')

    country = data.get('country')
    division = data.get('division')
    district = data.get('district')
    upazila = data.get('upazila')
    bank_branch_name = data.get('bank_branch_name')
    email = data.get('email')


    try:
        with transaction.atomic():
            organization_instance = organizationlst.objects.get(org_id=org_id)

            country_instance = lookup_values.objects.get(lookup_id=country) if country else None
            division_instance = lookup_values.objects.get(lookup_id=division) if division else None
            district_instance = lookup_values.objects.get(lookup_id=district) if district else None
            upazila_instance = lookup_values.objects.get(lookup_id=upazila) if upazila else None
            bank_branch_instance = lookup_values.objects.get(lookup_id=bank_branch_name) if bank_branch_name else None

            # Check if bank_id is provided for an update or add operation
            if bank_id and bank_id.isnumeric() and int(bank_id) > 0:
                # This is an update operation
                bank_data = bank_lists.objects.get(bank_id=bank_id)

                # Check if the provided bank_no or bank_name already exists for other orgs
                check_bank_no = bank_lists.objects.exclude(bank_id=bank_id).filter(bank_no=data.get('bank_no')).exists()
                check_bank_name = bank_lists.objects.exclude(bank_id=bank_id).filter(bank_name=data.get('bank_name')).exists()

                if check_bank_no:
                    return JsonResponse({'success': False, 'errmsg': 'Bank No Already Exists'})
                elif check_bank_name:
                    return JsonResponse({'success': False, 'errmsg': 'Bank Name Already Exists'})
            else:
                # This is an add operation
                # Check if the provided bank_no or bank_name already exists for other items
                check_bank_no = bank_lists.objects.filter(bank_no=data.get('bank_no')).exists()
                check_bank_name = bank_lists.objects.filter(bank_name=data.get('bank_name')).exists()

                if check_bank_no:
                    return JsonResponse({'success': False, 'errmsg': 'Bank No Already Exists'})
                elif check_bank_name:
                    return JsonResponse({'success': False, 'errmsg': 'Bank Name Already Exists'})

                bank_data = bank_lists()

            # Update or set the fields based on request data
            bank_data.bank_no = data.get('bank_no')
            bank_data.bank_name = data.get('bank_name')
            bank_data.account_no = data.get('account_no')
            bank_data.org_id = organization_instance
            bank_data.is_active = data.get('is_active', 0)
            bank_data.country = country_instance
            bank_data.division = division_instance
            bank_data.district = district_instance
            bank_data.upazila = upazila_instance
            bank_data.bank_branch = bank_branch_instance
            bank_data.email = email
            bank_data.fax = data.get('fax')
            bank_data.website = data.get('website')
            bank_data.hotline = data.get('hotline')
            bank_data.phone = data.get('phone')
            bank_data.address = data.get('address')

            # Save the image file if provided
            if 'bank_picture' in request.FILES:
                img_file = request.FILES['bank_picture']
                picture_image = Image.open(img_file)

                # Check if the image has an alpha channel (transparency)
                if picture_image.mode in ('RGBA', 'LA') or (picture_image.mode == 'P' and 'transparency' in picture_image.info):
                    # Convert image to RGB if it has an alpha channel
                    picture_image = picture_image.convert('RGB')

                # Resize the image to fit within 300x300 while maintaining aspect ratio
                picture_image.thumbnail((300, 300))

                # Convert the image to BytesIO and save to Django's ContentFile
                output = BytesIO()
                picture_image.save(output, format='JPEG')
                output.seek(0)

                # Save the resized logo to the organization's bank_picture field
                filename = default_storage.save('bank_pictures/' + img_file.name, ContentFile(output.read()))

                # Delete existing bank_picture before saving the new one
                if bank_data.bank_picture and bank_data.bank_picture.name != filename:
                    default_storage.delete(bank_data.bank_picture.path)

                bank_data.bank_picture = filename

            bank_data.ss_creator = request.user
            bank_data.ss_modifier = request.user
            bank_data.save()

            resp['success'] = True
            resp['msg'] = 'Saved successfully'
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)


# get banks value and show in the dropdown
@login_required()
def getBankSetupOptionsAPI(request):
    if request.method == 'GET':
        id_org = request.GET.get('id_org')

        if not id_org:
            return JsonResponse({'error': 'Missing organization or branch ID'}, status=400)

        try:
            org_instance = organizationlst.objects.get(pk=id_org)
        except (organizationlst.DoesNotExist, branchslist.DoesNotExist):
            return JsonResponse({'error': 'Invalid organization or branch ID'}, status=404)

        bank_options = bank_lists.objects.filter(is_active=True, org_id=org_instance).values('bank_id', 'bank_name')
        
        return JsonResponse({'bank_lists': list(bank_options)})

    return JsonResponse({'error': 'Invalid request method'}, status=405)



@login_required()
def getBankSetupListsAPI(request):
    banklst = bank_lists.objects.all()
    
    # Retrieve filter parameters from the frontend
    is_active = request.GET.get('is_active', None)
    org_id = request.GET.get('org_id', None)

    # Create an empty filter dictionary to store dynamic filter conditions
    filter_conditions = {}

    # Apply filters based on conditions
    if is_active is not None:
        filter_conditions['is_active'] = is_active

    if org_id is not None:
        filter_conditions['org_id'] = org_id

    # Apply dynamic filters to banklst
    bank_data = banklst.filter(**filter_conditions).all()
    
    # Convert bank data to a list of dictionaries
    bankData = []

    for bank in bank_data:
        picture_img_url = ''

        if bank.bank_picture:
            picture_img_url = bank.bank_picture.url

        bankData.append({
            'bank_id': bank.bank_id,
            'bank_name': bank.bank_name,
            'account_no': bank.account_no,
            'bank_branch': bank.bank_branch.name if bank.bank_branch else '',
            'bank_picture': picture_img_url,
            'phone': bank.phone,
            'address': bank.address,
            'is_active': str(bank.is_active),  # Ensure boolean is converted to string for JavaScript
        })

    # Return the filtered data as JSON
    return JsonResponse({'banklist_val': bankData})

# ============================ Mobile Banking setup (bKash / Nagad / Upay / uCash) ============================
from .models import mobile_bank_accounts, MOBILE_PROVIDERS, MOBILE_ACCOUNT_TYPES
from .pay_accounts import accounts_for, mode_kind, bank_label


def _user_org_list(user):
    if user.is_superuser:
        return organizationlst.objects.filter(is_active=True).all()
    if user.org_id is not None:
        return organizationlst.objects.filter(is_active=True, org_id=user.org_id).all()
    return organizationlst.objects.none()


def _user_can_org(user, org_id):
    return _user_org_list(user).filter(org_id=org_id).exists() if str(org_id or '').isdigit() else False


@login_required()
def mobileBankModalAPI(request):
    """Add / edit modal. ?mb_id= opens an existing account."""
    org_list = _user_org_list(request.user)
    mb_data = None
    mb_id = str(request.GET.get('mb_id') or '').strip()
    if mb_id.isdigit():
        mb_data = mobile_bank_accounts.objects.filter(mb_id=int(mb_id), org_id__in=org_list).first()
    branches = branchslist.objects.filter(org_id__in=org_list, is_active=True).order_by('branch_name')
    context = {
        'mb_data': mb_data,
        'org_list': org_list,
        'branches': branches,
        'providers': MOBILE_PROVIDERS,
        'account_types': MOBILE_ACCOUNT_TYPES,
    }
    return render(request, 'bank_setup/mobile_bank_form.html', context)


@login_required()
def addUpdateMobileBankAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    if request.method != 'POST':
        return JsonResponse(resp, status=405)
    data = request.POST
    mb_id = str(data.get('mb_id') or '').strip()
    org_id = str(data.get('org_id') or '').strip()
    branch_id = str(data.get('branch_id') or '').strip()
    provider = str(data.get('provider') or '').strip()
    account_name = (data.get('account_name') or '').strip()
    account_no = (data.get('account_no') or '').strip()
    account_type = (data.get('account_type') or 'Merchant').strip()

    if not _user_can_org(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Please select a valid Org.'})
    if provider not in dict(MOBILE_PROVIDERS):
        return JsonResponse({'success': False, 'errmsg': 'Please select the Mobile Banking (Bkash / Nagad / Upay / UCash).'})
    if not account_name:
        return JsonResponse({'success': False, 'errmsg': 'Account Name is required.'})
    if not account_no:
        return JsonResponse({'success': False, 'errmsg': 'Account / Wallet No is required.'})
    if account_type not in dict(MOBILE_ACCOUNT_TYPES):
        account_type = 'Merchant'

    try:
        with transaction.atomic():
            org_instance = organizationlst.objects.get(org_id=int(org_id))
            branch_instance = None
            if branch_id:
                branch_instance = branchslist.objects.filter(branch_id=branch_id, org_id=org_instance).first()
                if branch_instance is None:
                    return JsonResponse({'success': False, 'errmsg': 'Selected branch does not belong to this Org.'})

            dup = mobile_bank_accounts.objects.filter(org_id=org_instance, provider=provider, account_no=account_no)
            if mb_id.isdigit():
                mb = mobile_bank_accounts.objects.filter(mb_id=int(mb_id), org_id__in=_user_org_list(request.user)).first()
                if mb is None:
                    return JsonResponse({'success': False, 'errmsg': 'Mobile banking account not found.'})
                dup = dup.exclude(mb_id=mb.mb_id)
            else:
                mb = mobile_bank_accounts(ss_creator=request.user)
            if dup.exists():
                return JsonResponse({'success': False, 'errmsg': 'This %s number already exists for this Org.' % dict(MOBILE_PROVIDERS)[provider]})

            mb.provider = provider
            mb.account_name = account_name[:150]
            mb.account_no = account_no[:30]
            mb.account_type = account_type
            mb.org_id = org_instance
            mb.branch_id = branch_instance
            mb.remarks = (data.get('remarks') or '').strip()[:150] or None
            mb.is_active = str(data.get('is_active', '0')) in ('1', 'true', 'True', 'on')
            mb.ss_modifier = request.user
            mb.save()
            resp = {'success': True, 'msg': 'Saved successfully'}
    except Exception as e:
        resp['errmsg'] = str(e)
    return JsonResponse(resp)


@login_required()
def getMobileBankListsAPI(request):
    org_list = _user_org_list(request.user)
    qs = mobile_bank_accounts.objects.filter(org_id__in=org_list).select_related('branch_id')
    is_active = request.GET.get('is_active')
    org_id = request.GET.get('org_id')
    if is_active in ('True', 'False', 'true', 'false'):
        qs = qs.filter(is_active=(is_active.lower() == 'true'))
    if org_id and str(org_id).isdigit():
        qs = qs.filter(org_id=int(org_id))
    rows = [{
        'mb_id': m.mb_id,
        'provider': m.provider,
        'provider_name': m.provider_name,
        'account_name': m.account_name or '',
        'account_no': m.account_no or '',
        'account_type': m.account_type or '',
        'branch_name': m.branch_id.branch_name if m.branch_id else 'All Branches',
        'remarks': m.remarks or '',
        'is_active': str(m.is_active),
    } for m in qs.order_by('provider', 'account_name')]
    return JsonResponse({'mobile_banks': rows})


@login_required()
def getPayAccountsAPI(request):
    """Billing: accounts for the Bank Name dropdown. ?org_id=&branch_id=&pay_mode="""
    org_id = request.GET.get('org_id')
    pay_mode = request.GET.get('pay_mode')
    branch_id = request.GET.get('branch_id')
    # accounts of the logged-in user's org / branch; the page's org only when the user has none (superuser)
    from .pay_accounts import user_org_branch
    org_id, branch_id = user_org_branch(request.user, org_id, branch_id)
    if not _user_can_org(request.user, org_id):
        return JsonResponse({'kind': mode_kind(pay_mode), 'accounts': []})
    branch_id = int(branch_id) if str(branch_id or '').isdigit() else None
    return JsonResponse({'kind': mode_kind(pay_mode), 'accounts': accounts_for(int(org_id), pay_mode, branch_id)})
