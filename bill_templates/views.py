import json
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, ExpressionWrapper, F, FloatField, Sum, Count
from django.contrib.auth.decorators import login_required
from django.forms.models import model_to_dict
from organizations.models import organizationlst
from django.shortcuts import render
from django.views.decorators.http import require_POST
from . models import in_apps_templates, in_apps_template_sets
from . import catalog
from django.contrib.auth import get_user_model
User = get_user_model()

# Create your views here.
@login_required
def billTemplateManagerAPI(request):
    user = request.user

    # Retrieve organization list based on user privileges
    if user.is_superuser:
        org_list = organizationlst.objects.filter(is_active=True)
    elif user.org_id is not None:
        org_list = organizationlst.objects.filter(is_active=True, org_id=user.org_id)
    else:
        org_list = []

    context = {
        'org_list': org_list,
        'apps_catalog': catalog.catalog(),
    }

    return render(request, 'bill_templates/bill_templates.html', context)


@login_required
def getBillTempOptionManagerAPI(request):
    org_id = request.GET.get('org_filter')
    
    if org_id:
        try:
            # Fetch the organization to get the org_name
            organization = organizationlst.objects.get(org_id=org_id)
            # Retrieve appstemplate related to this organization
            appstemplate = in_apps_templates.objects.filter(org_id=org_id)
            
            data = [
                {
                    'temp_id': appstemp.temp_id,
                    'org_name': organization.org_name,  # Use organization instance to get org_name
                    'billing_temp': appstemp.billing_temp,
                    'inv_can_temp': appstemp.inv_can_temp,
                    'item_can_temp': appstemp.item_can_temp,
                    'refund_coll_temp': appstemp.refund_coll_temp,
                    'due_coll_temp': appstemp.due_coll_temp,
                    'ss_creator': appstemp.ss_creator.username if appstemp.ss_creator else '',
                    # names for the table (Select Bill Templates page)
                    'billing_name': catalog.display('billing', appstemp.billing_temp),
                    'inv_can_name': catalog.display('inv_cancel', appstemp.inv_can_temp),
                    'item_can_name': catalog.display('item_cancel', appstemp.item_can_temp),
                    'refund_coll_name': catalog.display('refund_coll', appstemp.refund_coll_temp),
                    'due_coll_name': catalog.display('due_coll', appstemp.due_coll_temp),
                }
                for appstemp in appstemplate
            ]
        except organizationlst.DoesNotExist:
            # If the organization does not exist, return an empty list
            data = []
    else:
        data = []

    return JsonResponse(data, safe=False)


@login_required
def saveAppsTemplateManagerAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST

    try:
        # Get the form data
        org_id = data.get('org')
        bill_template = data.get('bill_template')  # This corresponds to receipt_name
        inv_cancel_temps = data.get('inv_cancel_temps')
        item_cancel_temps = data.get('item_cancel_temps')
        refund_coll_temps = data.get('refund_coll_temps')
        due_coll_temps = data.get('due_coll_temps')

        # Fetch the organization instance
        org_instance = get_object_or_404(organizationlst, org_id=org_id)

        with transaction.atomic():
            # Use get_or_create to find the existing record or create a new one
            orgTemp_data, created = in_apps_templates.objects.get_or_create(
                org_id=org_instance,
                defaults={
                    'billing_temp': bill_template,  # Use correct field name from the model
                    'inv_can_temp': inv_cancel_temps,
                    'item_can_temp': item_cancel_temps,
                    'refund_coll_temp': refund_coll_temps,
                    'due_coll_temp': due_coll_temps,
                    'ss_creator': request.user,
                    'ss_modifier': request.user,
                }
            )

            if not created:
                # Update fields if the record already exists
                orgTemp_data.billing_temp = bill_template  # Use correct field name
                orgTemp_data.inv_can_temp = inv_cancel_temps
                orgTemp_data.item_can_temp = item_cancel_temps
                orgTemp_data.refund_coll_temp = refund_coll_temps
                orgTemp_data.due_coll_temp = due_coll_temps
                orgTemp_data.ss_modifier = request.user
                orgTemp_data.save()

            resp['success'] = True
            resp['msg'] = 'Saved successfully' if not created else 'Created successfully'

    except ValueError as ve:
        resp['errmsg'] = str(ve)
    except Exception as e:
        resp['errmsg'] = f"An error occurred: {str(e)}"

    return JsonResponse(resp)


# ============================ card picker (Select Bill Templates) ============================
def _org_allowed(user, org_id):
    """superuser: any org, others: only their own org"""
    if not org_id:
        return False
    if user.is_superuser:
        return True
    return str(getattr(user, 'org_id_id', None) or getattr(user, 'org_id', '') or '') == str(org_id)


def _set_row(s):
    return {
        'key': f'set:{s.set_id}',
        'id': s.set_id,
        'name': s.set_name,
        'base_shop': s.base_shop or '',
        'choices': {d: catalog.shop_of(d, getattr(s, info['field'])) for d, info in catalog.DOCS.items()},
    }


def _clean_choice(doc, shop):
    """a shop type that may be used for this screen ('' only for billing = standard POS)"""
    shop = (shop or '').strip()
    if not shop:
        return '' if doc == 'billing' else None
    return shop if catalog.available(doc, shop) else None


def _apply(org_instance, choices, user):
    """choices: {doc: shop}; only the docs given are changed"""
    rec = in_apps_templates.objects.filter(org_id=org_instance).first()
    if rec is None:
        rec = in_apps_templates(org_id=org_instance, ss_creator=user)
    for doc, shop in choices.items():
        setattr(rec, catalog.DOCS[doc]['field'], catalog.value(doc, shop) or None)
    rec.ss_modifier = user
    rec.save()
    return rec


@login_required
def getAppsTempStateAPI(request):
    """what each screen uses now + the org's own template sets"""
    org_id = request.GET.get('org_filter')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    rec = in_apps_templates.objects.filter(org_id=org_id).first()
    sets = [_set_row(s) for s in in_apps_template_sets.objects.filter(org_id=org_id, is_active=True).order_by('set_id')]
    return JsonResponse({'success': True, 'selected': catalog.selected(rec), 'saved': bool(rec), 'sets': sets})


@login_required
@require_POST
def selectAppsTemplateAPI(request):
    """
    use a template at once (no Save button):
      key "shop:<id>" with doc = one screen, or doc = "all" for every screen
      key "shop:" (empty)  billing only: the standard POS
      key "set:<id>"       one of your template sets: every screen
    """
    org_id = request.POST.get('org')
    doc = request.POST.get('doc', 'billing')
    key = request.POST.get('key', '')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    org_instance = get_object_or_404(organizationlst, org_id=org_id)
    first_time = not in_apps_templates.objects.filter(org_id=org_id).exists()

    if key.startswith('set:'):
        s = in_apps_template_sets.objects.filter(set_id=key[4:] or 0, org_id=org_id, is_active=True).first()
        if not s:
            return JsonResponse({'success': False, 'errmsg': 'Template set not found'})
        choices = {d: catalog.shop_of(d, getattr(s, info['field'])) for d, info in catalog.DOCS.items()}
        msg = f'“{s.set_name}” is in use now for every screen'
    elif key.startswith('shop:'):
        shop = key[5:]
        if doc == 'all':
            docs = list(catalog.DOCS)
        elif doc in catalog.DOCS:
            docs = [doc]
            # first choice for this organization: the other screens get the same shop type (no "Templates Not Found")
            if first_time and shop:
                docs = list(catalog.DOCS)
        else:
            return JsonResponse({'success': False, 'errmsg': 'Unknown screen'})
        choices = {}
        for d in docs:
            c = _clean_choice(d, shop)
            if c is None:
                if d == doc or doc == 'all' and d == 'billing':
                    return JsonResponse({'success': False, 'errmsg': 'Unknown template'})
                continue
            choices[d] = c
        name = catalog.SHOPS[shop]['name'] if shop in catalog.SHOPS else catalog.DEFAULT_BILLING['name']
        if doc == 'all' or len(choices) > 1:
            msg = f'{name} is in use now for every screen'
        else:
            msg = f'{name} is in use now for {catalog.DOCS[doc]["title"]}'
    else:
        return JsonResponse({'success': False, 'errmsg': 'Unknown template'})

    with transaction.atomic():
        _apply(org_instance, choices, request.user)
    return JsonResponse({'success': True, 'msg': msg})


@login_required
@require_POST
def saveAppsTempSetAPI(request):
    """create / update one of your template sets; use_it=1 also uses it at once"""
    org_id = request.POST.get('org')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    name = (request.POST.get('name') or '').strip()[:100]
    if not name:
        return JsonResponse({'success': False, 'errmsg': 'Template name is required'})
    try:
        raw = json.loads(request.POST.get('choices') or '{}')
    except ValueError:
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    choices = {}
    for d, info in catalog.DOCS.items():
        c = _clean_choice(d, raw.get(d))
        if c is None:
            return JsonResponse({'success': False, 'errmsg': f'Please choose a template for {info["title"]}'})
        choices[d] = c
    base = (request.POST.get('base_shop') or '')[:60]
    set_id = request.POST.get('set_id')
    use_it = str(request.POST.get('use_it', '')).lower() in ('1', 'true', 'on', 'yes')

    org_instance = get_object_or_404(organizationlst, org_id=org_id)
    with transaction.atomic():
        if set_id:
            s = in_apps_template_sets.objects.filter(set_id=set_id, org_id=org_id, is_active=True).first()
            if not s:
                return JsonResponse({'success': False, 'errmsg': 'Template set not found'})
        else:
            s = in_apps_template_sets(org_id=org_instance, ss_creator=request.user, base_shop=base or None)
        s.set_name = name
        for d, info in catalog.DOCS.items():
            setattr(s, info['field'], catalog.value(d, choices[d]) or None)
        s.ss_modifier = request.user
        s.save()
        if use_it:
            _apply(org_instance, choices, request.user)

    return JsonResponse({'success': True, 'msg': 'Template saved and in use now' if use_it else 'Template saved', 'set': _set_row(s)})


@login_required
@require_POST
def deleteAppsTempSetAPI(request):
    """remove one of your template sets (the screens keep what they use now)"""
    org_id = request.POST.get('org')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    s = in_apps_template_sets.objects.filter(set_id=request.POST.get('set_id') or 0, org_id=org_id, is_active=True).first()
    if not s:
        return JsonResponse({'success': False, 'errmsg': 'Template set not found'})
    s.is_active = False
    s.ss_modifier = request.user
    s.save()
    return JsonResponse({'success': True, 'msg': 'Template removed'})
