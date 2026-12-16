from django.db.models import Q
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse, Http404
from organizations.models import branchslist, organizationlst
from setup_modes.models import UItemplate_setup
from user_setup.models import store_access
from .forms import storeSetupForm, storeUpdateSetupForm
from store_setup.models import store
from django.contrib import messages
from django.template.loader import render_to_string
from django.contrib.auth import get_user_model
User = get_user_model()

# store setup
@login_required()
def store_setupAPI(request):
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

    return render(request, 'store_setup/store_setup.html', context)

#template loading
def load_templateAPI(request):
    org_id = request.GET.get('org_id')

    # Fetch the corresponding template based on org_id
    uitemp = UItemplate_setup.objects.filter(org_id=org_id).first()

    if uitemp:
        # Render the template to a string
        template_content = render_to_string(f'store_setup/{uitemp.uitemp_name}.html') if uitemp.uitemp_name else ""
    else:
        template_content = render_to_string('store_setup/not_found_temp.html')

    return JsonResponse({'template_content': template_content})


# store value click to show
@login_required()
def getStoreListAPI(request, store_id):

    try:
        store_list = get_object_or_404(store, store_id=store_id)

        store_Dtls = []

        store_Dtls.append({
            'store_id': store_list.store_id,
            'store_no': store_list.store_no,
            'store_name': store_list.store_name,
            'org_name': store_list.org_id.org_name if store_list.org_id else None,
            'branch_name': store_list.branch_id.branch_name if store_list.branch_id else None,
            'is_active': store_list.is_active,
            'is_general_store': store_list.is_general_store,
            'is_main_store': store_list.is_main_store,
            'is_sub_store': store_list.is_sub_store,
            'is_pos_report': store_list.is_pos_report,
            'is_not_countable': store_list.is_not_countable,
        })

        context = {
            'store_Dtls': store_Dtls,
        }

        return JsonResponse(context)
    except Exception as e:
        return JsonResponse({'error': str(e)})


@login_required()
def get_user_storesAPI(request):
    if request.user.is_authenticated:
        user_id = request.user.user_id

        # Accounts > Cash Points: when the user's branch uses cash points, billing shows only the cash points given to the user.
        # Staff can be given cash points of several branches: they see all of them (labelled with the branch) and the billing
        # form's Branch follows the cash point they pick (finance_accounts middleware), so each bill lands in its counter's branch.
        try:
            from finance_accounts.models import CashPoint, CashPointAccess, CashSession
            branch_id = request.user.branch_id
            staff = bool(request.user.is_staff or request.user.is_superuser)
            in_use = CashPoint.objects.filter(branch_id=branch_id, is_active=True).exists() if branch_id else False
            if staff and not in_use:
                in_use = CashPointAccess.objects.filter(user_id=request.user.pk, cash_point__is_active=True).exists()
        except Exception:
            in_use, staff = False, False
        # stock pages (reconciliation, opening stock, LP, GRN, transfer ...) send ?stock=1: they need the real stores, not the billing cash points
        if in_use and request.GET.get('stock') != '1':
            from finance_accounts.cashdesk import cp_store_ids, cp_allows, cp_default_store
            rows = CashPointAccess.objects.filter(user_id=request.user.pk, cash_point__is_active=True).select_related('cash_point')
            if not staff:
                rows = rows.filter(cash_point__branch_id=branch_id)
            rows = list(rows)
            several = len({r.cash_point.branch_id for r in rows}) > 1
            bnames = {}
            if several:
                from organizations.models import branchslist
                bnames = dict(branchslist.objects.filter(branch_id__in={r.cash_point.branch_id for r in rows}).values_list('branch_id', 'branch_name'))
            # own branch first, then the default cash point
            rows.sort(key=lambda r: (r.cash_point.branch_id != branch_id, not r.is_default, bnames.get(r.cash_point.branch_id, ''), r.cash_point.name))
            data = []
            for r in rows:
                if not cp_allows(r.cash_point, 'COLLECTION'):   # only cash points set up for Collection (billing)
                    continue
                sids = cp_store_ids(r.cash_point)
                dstore = cp_default_store(r.cash_point)
                snames = dict(store.objects.filter(store_id__in=sids).values_list('store_id', 'store_name'))
                for sid in sids:   # one choice per connected store
                    label = r.cash_point.name if len(sids) == 1 else '%s - %s' % (r.cash_point.name, snames.get(sid) or sid)
                    if several:
                        label = '%s: %s' % (bnames.get(r.cash_point.branch_id) or r.cash_point.branch_id, label)
                    data.append({'store_id': sid, 'store_name': label, 'is_default': bool(r.is_default and sid == dstore), 'is_default_store': sid == dstore,
                                 'cash_point_id': r.cash_point.pk, 'branch_id': r.cash_point.branch_id})
            if staff and branch_id:   # one default only: the own branch's default wins
                seen = False
                for d in data:
                    if d['is_default']:
                        d['is_default'], seen = (not seen), True
            # the cash point of the cashier's open session comes first
            try:
                sess = CashSession.objects.filter(user=request.user, status=CashSession.OPEN).order_by('-opened_on').first()
                if sess and sess.cash_point_id and any(d['cash_point_id'] == sess.cash_point_id for d in data):
                    for d in data:
                        d['is_default'] = (d['cash_point_id'] == sess.cash_point_id and d.get('is_default_store', True))
            except Exception:
                pass
            if data and not any(d['is_default'] for d in data):
                data[0]['is_default'] = True
            return JsonResponse({'stores': data, 'cash_points_in_use': True})

        user_stores = store_access.objects.filter(
            user_id=user_id,
            store_id__is_main_store=True
        ).values(
            'store_id',
            'store_id__store_name',
            'is_default'
        )

        data = [
            {
                'store_id': store['store_id'],
                'store_name': store['store_id__store_name'],
                'is_default': store['is_default']
            }
            for store in user_stores
        ]

        return JsonResponse({'stores': data})

    return JsonResponse({'error': 'User is not authenticated'}, status=401)

# ======================================== Org wise store API ========================================
# Org store list show
@login_required()
def getOrgStoreDataAPI(request):
    orgstoreoption = request.GET.get('orgstoreoption')
    org_store_search_query = request.GET.get('org_store_search_query', '')
    org_id_wise_store_filter = request.GET.get('org_id_wise_store_filter')

    filter_kwargs = Q()  # Initialize an empty Q object

    # Add search conditions only if store_search_query is not empty
    if org_store_search_query:
        filter_kwargs |= Q(store_name__icontains=org_store_search_query) | Q(store_no__icontains=org_store_search_query)

    # Add org_id filter condition only if org_id_wise_store_filter is not empty
    if org_id_wise_store_filter.isdigit():
        filter_kwargs &= Q(org_id=org_id_wise_store_filter)

    # Add is_active filter condition based on orgstoreoption
    if orgstoreoption == 'true':
        filter_kwargs &= Q(is_active=True)
    elif orgstoreoption == 'false':
        filter_kwargs &= Q(is_active=False)

    org_store_data = store.objects.filter(is_org_store=True).filter(filter_kwargs)

    data = []
    for orgstore_item in org_store_data:
        org_name = orgstore_item.org_id.org_name if orgstore_item.org_id else None
        data.append({
            'store_id': orgstore_item.store_id,
            'store_no': orgstore_item.store_no,
            'store_name': orgstore_item.store_name,
            'org_name': org_name,
            'is_active': orgstore_item.is_active
        })

    return JsonResponse({'data': data})


# store add/update view org wise
@login_required()
def orgStoreAddUpdateAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    store_id = data.get('store_id')

    try:
        with transaction.atomic():

            org_instance = organizationlst.objects.filter(org_id=data.get('org')).first()
            branch_instance = branchslist.objects.filter(branch_id=data.get('branch_name')).first()

            # Check if supplier_id is provided for an update or add operation
            if store_id and store_id.isnumeric() and int(store_id) > 0:
                # This is an update operation
                store_data = store.objects.get(store_id=store_id)

                # Check if the provided store_no or store_name already exists for other store
                checkstore_no = store.objects.exclude(store_id=store_id).filter(Q(store_no=data.get('store_no')) & Q(org_id=org_instance)).exists()
                checkstore_name = store.objects.exclude(store_id=store_id).filter(Q(store_name=data.get('store_name')) & Q(org_id=org_instance)).exists()

                if checkstore_no:
                    return JsonResponse({'success': False, 'errmsg': 'Store No. Already Exists'})
                elif checkstore_name:
                    return JsonResponse({'success': False, 'errmsg': 'Store Name Already Exists'})
            
            else:
                # This is an add operation
                # Check if the provided store_no or store_name already exists for other items
                checkstore_no = store.objects.filter(Q(store_no=data.get('store_no')) & Q(org_id=org_instance)).exists()
                checkstore_name = store.objects.filter(Q(store_name=data.get('store_name')) & Q(org_id=org_instance)).exists()

                if checkstore_no:
                    return JsonResponse({'success': False, 'errmsg': 'Store No. Already Exists'})
                elif checkstore_name:
                    return JsonResponse({'success': False, 'errmsg': 'Store Name Already Exists'})
                
                # This is an add operation
                store_data = store()

            # Update or set the fields based on request data
            store_data.store_no = data.get('store_no')
            store_data.store_name = data.get('store_name')
            store_data.org_id = org_instance
            store_data.branch_id = branch_instance
            store_data.is_active = data.get('is_active', 0)
            store_data.is_org_store = data.get('is_org_store', 0)
            store_data.is_branch_store = data.get('is_branch_store', 0)
            store_data.is_general_store = data.get('is_general_store', 0)
            store_data.is_main_store = data.get('is_main_store', 0)
            store_data.is_sub_store = data.get('is_sub_store', 0)
            store_data.is_pos_report = data.get('is_pos_report', 0)
            store_data.is_not_countable = data.get('is_not_countable', 0)
            store_data.ss_creator = request.user
            store_data.ss_modifier = request.user
            store_data.save()
            
            resp['success'] = True
            resp['msg'] = 'Saved successfully'
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)

# ======================================== Branch wise store API ========================================
# store list show
@login_required()
def get_store_dataAPI(request):
    storeoption = request.GET.get('storeoption')
    store_search_query = request.GET.get('store_search_query', '')
    org_id_wise_filter = request.GET.get('org_filter')
    branch_id_wise_filter = request.GET.get('branch_filter')

    filter_kwargs = Q()  # Initialize an empty Q object

    # Add search conditions only if store_search_query is not empty
    if store_search_query:
        filter_kwargs |= Q(store_name__icontains=store_search_query) | Q(store_no__icontains=store_search_query)

    # Add org_id filter condition only if org_id_wise_filter is not empty
    if org_id_wise_filter.isdigit():
        filter_kwargs &= Q(org_id=org_id_wise_filter)
    
    if branch_id_wise_filter.isdigit():
        filter_kwargs &= Q(branch_id=branch_id_wise_filter)

    # Add is_active filter condition based on storeoption
    if storeoption == 'true':
        filter_kwargs &= Q(is_active=True)
    elif storeoption == 'false':
        filter_kwargs &= Q(is_active=False)

    store_data = store.objects.filter(is_branch_store=True).filter(filter_kwargs)

    data = []
    for store_item in store_data:
        org_name = store_item.org_id.org_name if store_item.org_id else None
        branch_name = store_item.branch_id.branch_name if store_item.branch_id else None
        data.append({
            'store_id': store_item.store_id,
            'store_no': store_item.store_no,
            'store_name': store_item.store_name,
            'org_name': org_name,
            'branch_name': branch_name,
            'is_active': store_item.is_active
        })

    return JsonResponse({'data': data})


# store add/update view branch
@login_required()
def store_addupdateAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST
    store_id = data.get('store_id')

    try:
        with transaction.atomic():

            org_instance = organizationlst.objects.filter(org_id=data.get('org')).first()
            branch_instance = branchslist.objects.filter(branch_id=data.get('branch_name')).first()

            # Check if supplier_id is provided for an update or add operation
            if store_id and store_id.isnumeric() and int(store_id) > 0:
                # This is an update operation
                store_data = store.objects.get(store_id=store_id)

                # Check if the provided store_no or store_name already exists for other store
                checkstore_no = store.objects.exclude(store_id=store_id).filter(Q(store_no=data.get('store_no')) & Q(branch_id=branch_instance)).exists()
                checkstore_name = store.objects.exclude(store_id=store_id).filter(Q(store_name=data.get('store_name')) & Q(branch_id=branch_instance)).exists()

                if checkstore_no:
                    return JsonResponse({'success': False, 'errmsg': 'Store No. Already Exists'})
                elif checkstore_name:
                    return JsonResponse({'success': False, 'errmsg': 'Store Name Already Exists'})
            
            else:
                # This is an add operation
                # Check if the provided store_no or store_name already exists for other items
                checkstore_no = store.objects.filter(Q(store_no=data.get('store_no')) & Q(branch_id=branch_instance)).exists()
                checkstore_name = store.objects.filter(Q(store_name=data.get('store_name')) & Q(branch_id=branch_instance)).exists()

                if checkstore_no:
                    return JsonResponse({'success': False, 'errmsg': 'Store No. Already Exists'})
                elif checkstore_name:
                    return JsonResponse({'success': False, 'errmsg': 'Store Name Already Exists'})
                
                # This is an add operation
                store_data = store()

            # Update or set the fields based on request data
            store_data.store_no = data.get('store_no')
            store_data.store_name = data.get('store_name')
            store_data.org_id = org_instance
            store_data.branch_id = branch_instance
            store_data.is_active = data.get('is_active', 0)
            store_data.is_org_store = data.get('is_org_store', 0)
            store_data.is_branch_store = data.get('is_branch_store', 0)
            store_data.is_general_store = data.get('is_general_store', 0)
            store_data.is_main_store = data.get('is_main_store', 0)
            store_data.is_sub_store = data.get('is_sub_store', 0)
            store_data.is_pos_report = data.get('is_pos_report', 0)
            store_data.is_not_countable = data.get('is_not_countable', 0)
            store_data.ss_creator = request.user
            store_data.ss_modifier = request.user
            store_data.save()
            
            resp['success'] = True
            resp['msg'] = 'Saved successfully'
    except Exception as e:
        resp['errmsg'] = str(e)

    return JsonResponse(resp)