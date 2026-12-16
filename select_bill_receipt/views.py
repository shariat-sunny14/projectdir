import json
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, ExpressionWrapper, F, FloatField, Sum, Count
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.forms.models import model_to_dict
from organizations.models import organizationlst
from django.shortcuts import render
from . models import in_bill_receipts, in_receipt_layouts, in_receipt_print_prefs
from . import layouts
from django.contrib.auth import get_user_model
User = get_user_model()


def _org_allowed(user, org_id):
    """superuser: any org, others: only their own org"""
    if not org_id:
        return False
    if user.is_superuser:
        return True
    return str(getattr(user, 'org_id_id', None) or getattr(user, 'org_id', '') or '') == str(org_id)


# Create your views here.
@login_required
def selectBillReceiptManagerAPI(request):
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
        'layout_presets': layouts.preset_list(),
        'layout_options': layouts.options(),
        'header_designs': layouts.header_list(),
        'header_colors': layouts.color_list(),
    }

    return render(request, 'bill_receipt/bill_receipt.html', context)


@login_required
def getReceiptOptionManagerAPI(request):
    org_id = request.GET.get('org_filter')
    
    if org_id:
        try:
            # Fetch the organization to get the org_name
            organization = organizationlst.objects.get(org_id=org_id)
            # Retrieve receipts related to this organization
            receipts = in_bill_receipts.objects.filter(org_id=org_id)
            
            data = [
                {
                    'receipt_id': receipt.receipt_id,
                    'org_name': organization.org_name,  # Use organization instance to get org_name
                    'receipt_name': receipt.receipt_name,
                    'chalan_name': receipt.chalan_name,
                    'receipt_layout': layouts.resolve(org_id, 'receipt')['name'],
                    'chalan_layout': layouts.resolve(org_id, 'chalan')['name'],
                    'header_design': layouts.HEADER_DESIGNS.get(receipt.header_design or '', ('As the template',))[0],
                }
                for receipt in receipts
            ]
        except organizationlst.DoesNotExist:
            # If the organization does not exist, return an empty list
            data = []
    else:
        data = []

    return JsonResponse(data, safe=False)


@login_required
def saveSelectBillReceiptAPI(request):
    resp = {'success': False, 'errmsg': 'Failed'}
    data = request.POST

    try:
        # Get the form data
        org_id = data.get('org')
        bill_receipt = data.get('bill_receipt')  # This corresponds to receipt_name
        deliver_chalan = data.get('deliver_chalan')  # This corresponds to chalan_name

        # Fetch the organization instance
        org_instance = get_object_or_404(organizationlst, org_id=org_id)

        with transaction.atomic():
            # Use get_or_create to find the existing record or create a new one
            orgRec_data, created = in_bill_receipts.objects.get_or_create(
                org_id=org_instance,
                defaults={
                    'receipt_name': bill_receipt,  # Use correct field name from the model
                    'chalan_name': deliver_chalan,  # Use correct field name from the model
                    'ss_creator': request.user,
                    'ss_modifier': request.user,
                }
            )

            if not created:
                # Update fields if the record already exists (an empty select keeps the old value)
                if bill_receipt:
                    orgRec_data.receipt_name = bill_receipt  # Use correct field name
                if deliver_chalan:
                    orgRec_data.chalan_name = deliver_chalan  # Use correct field name
                orgRec_data.ss_modifier = request.user
                orgRec_data.save()

            resp['success'] = True
            resp['msg'] = 'Saved successfully' if not created else 'Created successfully'

    except ValueError as ve:
        resp['errmsg'] = str(ve)
    except Exception as e:
        resp['errmsg'] = f"An error occurred: {str(e)}"

    return JsonResponse(resp)


# ============================ print templates (layouts) ============================
def _layout_row(lay):
    return {
        'key': f'custom:{lay.layout_id}',
        'id': lay.layout_id,
        'name': lay.layout_name,
        'base_preset': lay.base_preset or '',
        'config': layouts.normalize(lay.config),
    }


@login_required
def getReceiptLayoutsAPI(request):
    """templates of one org + which ones are in use + a bill/chalan to preview with"""
    org_id = request.GET.get('org_filter')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)

    rec = in_bill_receipts.objects.filter(org_id=org_id).first()
    custom = [_layout_row(l) for l in in_receipt_layouts.objects.filter(org_id=org_id, is_active=True).order_by('layout_id')]

    sample = {'inv_id': None, 'chalan_id': None}
    try:
        from item_pos.models import invoice_list
        inv = invoice_list.objects.filter(org_id=org_id).order_by('-inv_id').first()
        sample['inv_id'] = inv.inv_id if inv else None
    except Exception:
        pass
    try:
        from deliver_chalan.models import delivery_Chalan_list
        ch = delivery_Chalan_list.objects.filter(org_id=org_id, inv_id__isnull=False).order_by('-chalan_id').first()
        if ch:
            sample['chalan_id'] = ch.chalan_id
            sample['chalan_inv_id'] = ch.inv_id_id
    except Exception:
        pass

    return JsonResponse({
        'success': True,
        'custom': custom,
        'selected': {
            'receipt': layouts.resolve(org_id, 'receipt')['key'],
            'chalan': layouts.resolve(org_id, 'chalan')['key'],
        },
        'formats': {
            'receipt': rec.receipt_name if rec else '',
            'chalan': rec.chalan_name if rec else '',
        },
        'style': layouts.receipt_style(org_id, 'receipt'),
        'styles': {
            'receipt': layouts.receipt_style(org_id, 'receipt'),
            'chalan': layouts.receipt_style(org_id, 'chalan'),
        },
        'sample': sample,
        'header': layouts.header_design(org_id),
        'header_color': layouts.header_color(org_id),
        'org': _org_info(org_id),
    })


def _org_info(org_id):
    """company details for the header design previews (same fields the bill uses)"""
    o = organizationlst.objects.filter(org_id=org_id).first()
    if not o:
        return {}
    try:
        logo = o.org_logo.url if o.org_logo else None
    except Exception:
        logo = None
    return {
        'org_name': o.org_name, 'address': o.address, 'phone': o.phone, 'hotline': o.hotline,
        'fax': o.fax, 'email': o.email, 'website': o.website, 'org_logo': logo,
    }


@login_required
@require_POST
def selectHeaderDesignAPI(request):
    """Header (letterhead) design of the company, for the bill receipt and the delivery chalan.
    design = a key of layouts.HEADER_DESIGNS, or '' = as the print template says"""
    org_id = request.POST.get('org')
    design = (request.POST.get('design') or '').strip()
    color = (request.POST.get('color') or '').strip().lower()
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    if design and design not in layouts.HEADER_DESIGNS:
        return JsonResponse({'success': False, 'errmsg': 'Unknown header design'})
    if color and not layouts.HEX.match(color):
        return JsonResponse({'success': False, 'errmsg': 'Unknown colour'})
    org_instance = get_object_or_404(organizationlst, org_id=org_id)
    with transaction.atomic():
        rec, created = in_bill_receipts.objects.get_or_create(
            org_id=org_instance,
            defaults={'receipt_name': 'board_receipt_with_header', 'chalan_name': 'board_chalan_with_header',
                      'ss_creator': request.user, 'ss_modifier': request.user})
        # only what was sent is changed: design and / or color
        if 'design' in request.POST:
            rec.header_design = design
        if 'color' in request.POST:
            rec.header_color = color
        rec.ss_modifier = request.user
        rec.save()
    if 'design' in request.POST:
        name = layouts.HEADER_DESIGNS[design][0] if design else 'Header as the template says'
        msg = '%s is in use now' % name
    else:
        msg = 'Header colour saved' if color else 'Header colour: as the template'
    return JsonResponse({'success': True, 'msg': msg})


def _set_selected(org_instance, doc, key, user):
    rec, created = in_bill_receipts.objects.get_or_create(
        org_id=org_instance,
        defaults={
            'receipt_name': 'board_receipt_with_header',
            'chalan_name': 'board_chalan_with_header',
            'ss_creator': user,
            'ss_modifier': user,
        }
    )
    # the format selects are gone: a print template always prints on the Pad format
    if doc in ('receipt', 'both'):
        rec.receipt_layout = key
        if not (rec.receipt_name or '').startswith('board_receipt'):
            rec.receipt_name = 'board_receipt_with_header'
    if doc in ('chalan', 'both'):
        rec.chalan_layout = key
        if not (rec.chalan_name or '').startswith('board_chalan'):
            rec.chalan_name = 'board_chalan_with_header'
    rec.ss_modifier = user
    rec.save()


@login_required
@require_POST
def selectReceiptLayoutAPI(request):
    """use a ready-made or own template for the bill receipt / delivery chalan"""
    org_id = request.POST.get('org')
    doc = request.POST.get('doc', 'receipt')
    key = request.POST.get('key', '')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    if doc not in ('receipt', 'chalan', 'both'):
        return JsonResponse({'success': False, 'errmsg': 'Unknown document'})
    if key.startswith('preset:'):
        if key[7:] not in layouts.PRESETS:
            return JsonResponse({'success': False, 'errmsg': 'Unknown template'})
    elif key.startswith('custom:'):
        if not in_receipt_layouts.objects.filter(layout_id=key[7:], org_id=org_id, is_active=True).exists():
            return JsonResponse({'success': False, 'errmsg': 'Template not found'})
    else:
        return JsonResponse({'success': False, 'errmsg': 'Unknown template'})

    org_instance = get_object_or_404(organizationlst, org_id=org_id)
    with transaction.atomic():
        _set_selected(org_instance, doc, key, request.user)
    return JsonResponse({'success': True, 'msg': 'Template in use now'})


@login_required
@require_POST
def saveReceiptLayoutAPI(request):
    """create / update an own template; use_for = receipt | chalan | both | '' """
    org_id = request.POST.get('org')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    name = (request.POST.get('name') or '').strip()[:100]
    if not name:
        return JsonResponse({'success': False, 'errmsg': 'Template name is required'})
    cfg = layouts.normalize(request.POST.get('config') or '{}')
    base = (request.POST.get('base_preset') or '')[:60]
    use_for = request.POST.get('use_for', '')
    layout_id = request.POST.get('layout_id')

    org_instance = get_object_or_404(organizationlst, org_id=org_id)
    with transaction.atomic():
        if layout_id:
            lay = in_receipt_layouts.objects.filter(layout_id=layout_id, org_id=org_id, is_active=True).first()
            if not lay:
                return JsonResponse({'success': False, 'errmsg': 'Template not found'})
        else:
            lay = in_receipt_layouts(org_id=org_instance, ss_creator=request.user, base_preset=base or None)
        lay.layout_name = name
        lay.config = json.dumps(cfg)
        lay.ss_modifier = request.user
        lay.save()
        if use_for in ('receipt', 'chalan', 'both'):
            _set_selected(org_instance, use_for, f'custom:{lay.layout_id}', request.user)

    return JsonResponse({'success': True, 'msg': 'Template saved', 'layout': _layout_row(lay)})


@login_required
@require_POST
def deleteReceiptLayoutAPI(request):
    org_id = request.POST.get('org')
    layout_id = request.POST.get('layout_id')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    lay = in_receipt_layouts.objects.filter(layout_id=layout_id, org_id=org_id, is_active=True).first()
    if not lay:
        return JsonResponse({'success': False, 'errmsg': 'Template not found'})
    key = f'custom:{lay.layout_id}'
    with transaction.atomic():
        lay.is_active = False
        lay.ss_modifier = request.user
        lay.save()
        # a removed template that was in use falls back to the ready-made one it came from
        fallback = 'preset:' + (lay.base_preset if lay.base_preset in layouts.PRESETS else 'classic')
        rec = in_bill_receipts.objects.filter(org_id=org_id).first()
        if rec:
            if rec.receipt_layout == key:
                rec.receipt_layout = fallback
            if rec.chalan_layout == key:
                rec.chalan_layout = fallback
            rec.save()
    return JsonResponse({'success': True, 'msg': 'Template removed'})


# ---------------- print window: each user's own settings ----------------
PREF_FIELDS = ('layout', 'style', 'font_size', 'font_family', 'sign_offset', 'header', 'header_color')


@login_required
def receiptPrintPrefAPI(request):
    """
    The user's own print window settings, kept until they change them.
    GET  ?doc=receipt|chalan -> {footer, layout, style, font_size, font_family, sign_offset}
    POST doc + any of: footer=1|0, layout, style, font_size, font_family, sign_offset
         (only the fields sent are changed; an empty / default value goes back to the default)
    """
    doc = request.POST.get('doc') if request.method == 'POST' else request.GET.get('doc')
    if doc not in ('receipt', 'chalan'):
        return JsonResponse({'success': False, 'errmsg': 'Unknown document'}, status=400)
    if request.method == 'POST':
        values = {}
        if 'footer' in request.POST:
            values['footer'] = str(request.POST.get('footer', '')).lower() in ('1', 'true', 'on', 'yes')
        for f in PREF_FIELDS:
            if f in request.POST:
                values[f] = layouts.clean_pref(f, request.POST.get(f))
        lay = values.get('layout')
        if lay and lay.startswith('custom:'):
            # an own template of the user's org only
            org_id = getattr(request.user, 'org_id_id', None)
            q = in_receipt_layouts.objects.filter(layout_id=lay[7:], is_active=True)
            if not request.user.is_superuser:
                q = q.filter(org_id=org_id)
            if not q.exists():
                values['layout'] = None
        if values:
            in_receipt_print_prefs.objects.update_or_create(user=request.user, doc=doc, defaults=values)
        pref = in_receipt_print_prefs.objects.filter(user=request.user, doc=doc).first()
        return JsonResponse(dict(layouts.pref_dict(pref), success=True))
    pref = in_receipt_print_prefs.objects.filter(user=request.user, doc=doc).first()
    return JsonResponse(dict(layouts.pref_dict(pref), success=True))


@login_required
@require_POST
def selectReceiptStyleAPI(request):
    """Bill design for the org: doc = receipt | chalan, style = 'old' or 'new'"""
    org_id = request.POST.get('org')
    style = request.POST.get('style')
    doc = request.POST.get('doc') or 'receipt'
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'success': False, 'errmsg': 'Not allowed'}, status=403)
    if doc not in ('receipt', 'chalan'):
        return JsonResponse({'success': False, 'errmsg': 'Unknown document'})
    if style not in layouts.STYLES:
        return JsonResponse({'success': False, 'errmsg': 'Unknown design'})
    org_instance = get_object_or_404(organizationlst, org_id=org_id)
    with transaction.atomic():
        rec, created = in_bill_receipts.objects.get_or_create(
            org_id=org_instance,
            defaults={'receipt_name': 'board_receipt_with_header', 'chalan_name': 'board_chalan_with_header',
                      'ss_creator': request.user, 'ss_modifier': request.user})
        if doc == 'chalan':
            rec.chalan_style = style
            if not (rec.chalan_name or '').startswith('board_chalan'):
                rec.chalan_name = 'board_chalan_with_header'
        else:
            rec.receipt_style = style
            if not (rec.receipt_name or '').startswith('board_receipt'):
                rec.receipt_name = 'board_receipt_with_header'
        rec.ss_modifier = request.user
        rec.save()
    return JsonResponse({'success': True, 'msg': '%s is in use now' % layouts.style_label(style, doc)})
