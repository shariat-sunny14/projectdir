"""
Quotation app
-------------
Client ke price quotation pathanor jonno: client info + item + price.
- Kono payment info nai
- Stock theke kichu kome na (shudhu item list/price dekhay)
Pages:
    /quotation/            quotation form (notun / ?id=... diye edit)
    /quotation_list/       quotation list (invoice list er moto)
    /quotation_print/?id=  print / PDF (billing receipt er TBOX print template)
Terms & Conditions: user nijer moto template setup kore rakhe (quotationTerms), form e dropdown theke boshe.
"""
import json
from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET, require_POST
from num2words import num2words

from item_setup.models import item_supplierdtl, items
from organizations.models import branchslist, organizationlst
from others_setup.models import item_uom
from registrations.models import in_registrations
from select_bill_receipt import layouts as receipt_layouts
from user_setup.models import access_list

from .models import QUOTATION_STATUS, dhaka_today, quotationDtls, quotations, quotationTerms

STATUS_KEYS = {k for k, _ in QUOTATION_STATUS}


# ================================== helpers ==================================
def _org_list(user):
    if user.is_superuser:
        return organizationlst.objects.filter(is_active=True)
    if getattr(user, 'org_id', None) is not None:
        return organizationlst.objects.filter(is_active=True, org_id=user.org_id)
    return organizationlst.objects.none()


def _org_allowed(user, org_id):
    """Superuser shob org; onnora shudhu nijer org."""
    if not org_id:
        return False
    if user.is_superuser:
        return True
    return str(getattr(user, 'org_id', None) or '') == str(org_id)


def _f(v, default=0.0):
    try:
        if v in (None, ''):
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def _date(v):
    if not v:
        return None
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def _clean(v, n=None):
    v = (v or '').strip() if isinstance(v, str) else ('' if v is None else str(v))
    return v[:n] if n else v


def _has_access(user, code):
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=code, is_active=True).exists()


def _script_json(value):
    """<script type="application/json"> er moddhe safe JSON"""
    s = json.dumps(value, default=str).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return mark_safe(s)


def _quotation_dict(q, with_items=False):
    data = {
        'quotation_id': q.quotation_id,
        'quotation_no': q.quotation_no or str(q.quotation_id),
        'quotation_date': q.quotation_date.strftime('%Y-%m-%d') if q.quotation_date else '',
        'valid_until': q.valid_until.strftime('%Y-%m-%d') if q.valid_until else '',
        'org_id': q.org_id_id,
        'branch_id': q.branch_id_id,
        'reg_id': q.reg_id_id,
        'customer_name': q.customer_name or '',
        'company_name': q.company_name or '',
        'attention_to': q.attention_to or '',
        'mobile_number': q.mobile_number or '',
        'email': q.email or '',
        'address': q.address or '',
        'subject': q.subject or '',
        'reference_no': q.reference_no or '',
        'terms_conditions': q.terms_conditions or '',
        'remarks': q.remarks or '',
        'total_amount': round(q.total_amount or 0, 2),
        'item_dis_amt': round(q.item_dis_amt or 0, 2),
        'gross_dis_amt': round(q.gross_dis_amt or 0, 2),
        'vat_tax_per': q.vat_tax_per or 0,
        'vat_tax_amt': round(q.vat_tax_amt or 0, 2),
        'other_charge_name': q.other_charge_name or '',
        'other_charge_amt': round(q.other_charge_amt or 0, 2),
        'net_amount': round(q.net_amount or 0, 2),
        'status': q.status,
        'status_label': q.get_status_display(),
        'is_cancel': q.is_cancel,
        'created_by': (f"{q.ss_creator.first_name or ''} {q.ss_creator.last_name or ''}".strip() or q.ss_creator.username) if q.ss_creator_id else '',
    }
    if with_items:
        data['items'] = [{
            'item_id': d.item_id_id,
            'item_no': d.item_no or '',
            'item_name': d.item_name or '',
            'item_description': d.item_description or '',
            'qty': d.qty,
            'item_uom_id': d.item_uom_id_id,
            'item_uom': d.item_uom_id.item_uom_name if d.item_uom_id_id else '',
            'sales_rate': d.sales_rate,
            'item_w_dis': d.item_w_dis,
            'line_total': d.line_total,
        } for d in q.quotation_id2quotationdtl.select_related('item_uom_id').all()]
    return data


def calculate_totals(lines, gross_dis_amt, vat_tax_per, other_charge_amt):
    """
    lines: [{'qty', 'sales_rate', 'item_w_dis'}, ...] (in place e line_total, gross_dis, gross_vat_tax bose)
    Billing er motoi: item total - item discount - gross discount + VAT + other charge
    """
    total_amount = 0.0
    item_dis = 0.0
    for ln in lines:
        gross = ln['qty'] * ln['sales_rate']
        ln['item_w_dis'] = min(max(ln['item_w_dis'], 0), gross) if gross > 0 else 0
        ln['line_total'] = round(gross - ln['item_w_dis'], 2)
        total_amount += gross
        item_dis += ln['item_w_dis']

    sub_total = total_amount - item_dis
    gross_dis_amt = min(max(gross_dis_amt, 0), max(sub_total, 0))
    after_dis = sub_total - gross_dis_amt
    vat_tax_per = max(vat_tax_per, 0)
    vat_amt = round(after_dis * vat_tax_per / 100, 2)
    other_charge_amt = max(other_charge_amt, 0)

    # header discount / VAT line onujayi bhag kore rakha (report er jonno)
    for ln in lines:
        share = (ln['line_total'] / sub_total) if sub_total > 0 else 0
        ln['gross_dis'] = round(gross_dis_amt * share, 4)
        ln['gross_vat_tax'] = round(vat_amt * share, 4)

    net = round(after_dis + vat_amt + other_charge_amt, 2)
    return {
        'total_amount': round(total_amount, 2),
        'item_dis_amt': round(item_dis, 2),
        'gross_dis_amt': round(gross_dis_amt, 2),
        'vat_tax_per': vat_tax_per,
        'vat_tax_amt': vat_amt,
        'other_charge_amt': round(other_charge_amt, 2),
        'net_amount': net,
    }


# ================================== pages ==================================
@login_required()
def quotation_formAPI(request):
    user = request.user
    edit_data = None
    qid = request.GET.get('id')
    if qid:
        q = quotations.objects.select_related('ss_creator').filter(
            Q(quotation_id=qid) if str(qid).isdigit() else Q(quotation_no=qid)
        ).first() if str(qid).strip() else None
        if q and _org_allowed(user, q.org_id_id) and not q.is_cancel:
            edit_data = _quotation_dict(q, with_items=True)

    last_qt = quotations.objects.filter(ss_creator=user, is_cancel=False).order_by('-quotation_id').first()

    context = {
        'org_list': _org_list(user),
        'edit_json': _script_json(edit_data),
        'is_edit': bool(edit_data),
        'edit_no': edit_data['quotation_no'] if edit_data else '',
        'last_qt': last_qt,
        'status_list': QUOTATION_STATUS,
        'today': dhaka_today().strftime('%Y-%m-%d'),
        'quotation_list_access': _has_access(user, '/quotation_list/'),
    }
    return render(request, 'quotation/quotation_form.html', context)


@login_required()
def quotation_listAPI(request):
    user = request.user
    context = {
        'org_list': _org_list(user),
        'status_list': QUOTATION_STATUS,
        'quotation_access': _has_access(user, '/quotation/'),
        # billing page er access thakle 'Make Bill' button dekhabe
        'billing_access': access_list.objects.filter(user_id=user, feature_id__feature_page_link__icontains='item_pos_billing', is_active=True).exists(),
    }
    return render(request, 'quotation/quotation_list.html', context)


# ================================== list data ==================================
@login_required()
@require_POST
def get_quotation_listAPI(request):
    try:
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')
        if not _org_allowed(request.user, org_id):
            return JsonResponse({'error': 'Organization not allowed.'}, status=403)

        qs = quotations.objects.filter(org_id=org_id).select_related('ss_creator')
        if branch_id:
            qs = qs.filter(branch_id=branch_id)

        search = _clean(request.POST.get('search'))
        if search:
            qs = qs.filter(
                Q(mobile_number__icontains=search) | Q(quotation_no__icontains=search)
                | Q(customer_name__icontains=search) | Q(company_name__icontains=search)
            )
        else:
            start, end = _date(request.POST.get('start_date')), _date(request.POST.get('end_date'))
            if not (start and end):
                return JsonResponse({'error': 'Start date or end date is missing.'}, status=400)
            qs = qs.filter(quotation_date__range=(start, end))

        status = request.POST.get('status')
        if status == 'cancel':
            qs = qs.filter(is_cancel=True)
        elif status in STATUS_KEYS:
            qs = qs.filter(status=status, is_cancel=False)
        elif request.POST.get('show_cancel') != '1':
            qs = qs.filter(is_cancel=False)

        qs = qs.annotate(item_count=Count('quotation_id2quotationdtl')).order_by('-quotation_id')

        rows = []
        for q in qs:
            d = _quotation_dict(q)
            d['item_count'] = q.item_count
            rows.append(d)
        return JsonResponse({'quotations': rows})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# ================================== lookups ==================================
@login_required()
@require_GET
def quotation_search_itemsAPI(request):
    """Item search: stock lagbe na, shob active item (org wise). Supplier dile shudhu oi supplier er item."""
    org_id = request.GET.get('org_id')
    query = _clean(request.GET.get('query'))
    supplier_id = _clean(request.GET.get('supplier_id'))
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'data': []})
    qs = items.objects.filter(is_active=True, org_id=org_id).select_related('type_id', 'item_uom_id')
    # billing page er motoi: '1' = All Supplier
    if supplier_id and supplier_id != '1' and supplier_id.isdigit():
        qs = qs.filter(item_supplierdtl__supplier_id=supplier_id)
    if query:
        qs = qs.filter(Q(item_name__icontains=query) | Q(item_no__icontains=query) | Q(item_id__icontains=query))
    qs = qs.distinct().prefetch_related(Prefetch(
        'item_supplierdtl_set',
        queryset=item_supplierdtl.objects.select_related('supplier_id').only('item_id', 'supplier_id__supplier_name'),
        to_attr='supp_rows',
    ))
    data = []
    for it in qs.order_by('item_name')[:100]:
        supp = next((r.supplier_id.supplier_name for r in it.supp_rows if r.supplier_id_id), '')
        data.append({
            'item_id': it.item_id,
            'item_no': it.item_no or '',
            'item_name': it.item_name or '',
            'item_type': it.type_id.type_name if it.type_id_id else '',
            'item_uom_id': it.item_uom_id_id,
            'item_uom': it.item_uom_id.item_uom_name if it.item_uom_id_id else '',
            'item_supplier': supp or '',
            'item_price': _f(it.sales_price),
        })
    return JsonResponse({'data': data})


@login_required()
@require_GET
def quotation_uom_listAPI(request):
    org_id = request.GET.get('org_id')
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'data': []})
    data = list(item_uom.objects.filter(is_active=True).filter(Q(org_id=org_id) | Q(org_id=None))
                .order_by('item_uom_name').values('item_uom_id', 'item_uom_name'))
    return JsonResponse({'data': data})


@login_required()
@require_GET
def quotation_search_clientsAPI(request):
    """Registered client search (CN / name / mobile)."""
    org_id = request.GET.get('org_id')
    query = _clean(request.GET.get('query'))
    if not _org_allowed(request.user, org_id) or not query:
        return JsonResponse({'data': []})
    qs = in_registrations.objects.filter(org_id=org_id).filter(
        Q(full_name__icontains=query) | Q(mobile_number__icontains=query) | Q(customer_no__icontains=query)
    ).order_by('full_name')[:50]
    data = [{
        'reg_id': r.reg_id,
        'customer_no': r.customer_no or '',
        'full_name': r.full_name or '',
        'mobile_number': r.mobile_number or '',
        'email': r.email or '',
        'address': r.address or '',
    } for r in qs]
    return JsonResponse({'data': data})


@login_required()
@require_GET
def quotation_branch_infoAPI(request):
    """Branch er default VAT % (form e auto boshano hoy, change kora jay)."""
    b = branchslist.objects.filter(branch_id=request.GET.get('branch_id')).first()
    if not b or not _org_allowed(request.user, b.org_id_id):
        return JsonResponse({'vat_tax_per': 0})
    return JsonResponse({'vat_tax_per': getattr(b, 'vat_tax_per', 0) or 0})


# ================================== quotation -> billing ==================================
@login_required()
@require_GET
def quotation_to_billAPI(request):
    """
    Billing page (/item_pos_billing/?quotation_id=..) ei data niye notun bill er form bhore.
    Kichu save/change hoy na. Custom item (item_id chara) billing e jay na, tai 'skipped' e pathano hoy.
    """
    qid = _clean(request.GET.get('id'))
    q = None
    if qid:
        q = quotations.objects.filter(Q(quotation_id=qid) if qid.isdigit() else Q(quotation_no=qid)).first()
    if not q or not _org_allowed(request.user, q.org_id_id):
        return JsonResponse({'success': False, 'errmsg': 'Quotation not found.'})
    if q.is_cancel:
        return JsonResponse({'success': False, 'errmsg': f'Quotation {q.quotation_no} cancelled. Age restore korun.'})

    items_out, skipped = [], []
    for d in q.quotation_id2quotationdtl.all():
        if not d.item_id_id:
            skipped.append(d.item_name or '')
            continue
        items_out.append({
            'item_id': d.item_id_id,
            'item_name': d.item_name or '',
            'qty': d.qty,
            'rate': d.sales_rate,
            'item_w_dis': round(d.item_w_dis or 0, 2),
        })
    remarks = f"Quotation: {q.quotation_no}"
    if q.remarks:
        remarks += f" | {q.remarks}"
    return JsonResponse({
        'success': True,
        'quotation': {
            'quotation_id': q.quotation_id,
            'quotation_no': q.quotation_no or str(q.quotation_id),
            'org_id': q.org_id_id,
            'branch_id': q.branch_id_id,
            'reg_id': q.reg_id_id or '',
            'customer_name': q.customer_name or '',
            'mobile_number': q.mobile_number or '',
            'address': q.address or q.company_name or '',
            'remarks': remarks[:300],
            'gross_dis_amt': round(q.gross_dis_amt or 0, 2),
            'vat_tax_per': q.vat_tax_per or 0,
            'other_charge_name': q.other_charge_name or '',
            'other_charge_amt': round(q.other_charge_amt or 0, 2),
        },
        'items': items_out,
        'skipped': skipped,
    })


# ================================== terms & conditions setup ==================================
def _terms_dict(t):
    return {
        'terms_id': t.terms_id,
        'title': t.title or '',
        'terms_text': t.terms_text or '',
        'branch_id': t.branch_id_id,
        'branch_name': t.branch_id.branch_name if t.branch_id_id else 'All Branch',
        'is_default': t.is_default,
    }


@login_required()
@require_GET
def quotation_terms_listAPI(request):
    """Org er active terms (oi branch er + shob branch er). default_id = branch default age, na hole org default."""
    org_id = request.GET.get('org_id')
    branch_id = _clean(request.GET.get('branch_id'))
    if not _org_allowed(request.user, org_id):
        return JsonResponse({'data': [], 'default_id': None})
    qs = quotationTerms.objects.filter(org_id=org_id, is_active=True).select_related('branch_id')
    if branch_id.isdigit():
        qs = qs.filter(Q(branch_id=None) | Q(branch_id=branch_id))
    else:
        qs = qs.filter(branch_id=None)
    rows = [_terms_dict(t) for t in qs]
    default_id = next((r['terms_id'] for r in rows if r['is_default'] and r['branch_id']), None) \
        or next((r['terms_id'] for r in rows if r['is_default']), None)
    return JsonResponse({'data': rows, 'default_id': default_id})


@login_required()
@require_POST
def quotation_terms_saveAPI(request):
    user = request.user
    org_id = request.POST.get('org_id')
    if not _org_allowed(user, org_id):
        return JsonResponse({'status': 'failed', 'msg': 'Organization not allowed.'}, status=403)
    title = _clean(request.POST.get('title'), 100)
    terms_text = _clean(request.POST.get('terms_text'))
    if not title:
        return JsonResponse({'status': 'failed', 'msg': 'Title is required.'}, status=400)
    if not terms_text:
        return JsonResponse({'status': 'failed', 'msg': 'Terms text is required.'}, status=400)

    branch = None
    branch_id = _clean(request.POST.get('branch_id'))
    if branch_id:
        branch = branchslist.objects.filter(branch_id=branch_id, org_id=org_id).first() if branch_id.isdigit() else None
        if not branch:
            return JsonResponse({'status': 'failed', 'msg': 'Branch not found for this organization.'}, status=400)
    is_default = request.POST.get('is_default') in ('1', 'true', 'on')

    with transaction.atomic():
        tid = _clean(request.POST.get('terms_id'))
        if tid:
            t = quotationTerms.objects.select_for_update().filter(terms_id=tid if tid.isdigit() else 0, org_id=org_id, is_active=True).first()
            if not t:
                return JsonResponse({'status': 'failed', 'msg': 'Terms not found.'}, status=404)
        else:
            t = quotationTerms(org_id_id=org_id, ss_creator=user)
        t.branch_id = branch
        t.title = title
        t.terms_text = terms_text
        t.is_default = is_default
        t.ss_modifier = user
        t.save()
        if is_default:
            # same scope (org + oi branch / All Branch) e ekta-i default thakbe
            quotationTerms.objects.filter(org_id=org_id, branch_id=branch, is_default=True).exclude(terms_id=t.terms_id).update(is_default=False)

    return JsonResponse({'status': 'success', 'msg': f'Terms "{t.title}" saved.', 'terms_id': t.terms_id})


@login_required()
@require_POST
def quotation_terms_deleteAPI(request):
    tid = _clean(request.POST.get('terms_id'))
    t = quotationTerms.objects.filter(terms_id=tid, is_active=True).first() if tid.isdigit() else None
    if not t or not _org_allowed(request.user, t.org_id_id):
        return JsonResponse({'status': 'failed', 'msg': 'Terms not found.'}, status=404)
    t.is_active = False
    t.is_default = False
    t.ss_modifier = request.user
    t.save()
    return JsonResponse({'status': 'success', 'msg': f'Terms "{t.title}" deleted.'})


# ================================== save ==================================
@login_required()
@require_POST
def save_quotationAPI(request):
    user = request.user
    try:
        data = json.loads(request.body or '{}')
    except ValueError:
        return JsonResponse({'status': 'failed', 'msg': 'Invalid data.'}, status=400)

    org_id = data.get('org_id')
    branch_id = data.get('branch_id')
    if not _org_allowed(user, org_id):
        return JsonResponse({'status': 'failed', 'msg': 'Organization not allowed.'}, status=403)
    branch = branchslist.objects.filter(branch_id=branch_id, org_id=org_id).first() if branch_id else None
    if branch_id and not branch:
        return JsonResponse({'status': 'failed', 'msg': 'Branch not found for this organization.'}, status=400)

    customer_name = _clean(data.get('customer_name'), 150)
    if not customer_name:
        return JsonResponse({'status': 'failed', 'msg': "Client's name is required."}, status=400)

    # ---- items ----
    raw_items = data.get('items') or []
    item_ids = [r.get('item_id') for r in raw_items if r.get('item_id')]
    item_map = {i.item_id: i for i in items.objects.filter(item_id__in=item_ids, org_id=org_id)}
    uom_ids = [r.get('item_uom_id') for r in raw_items if r.get('item_uom_id')]
    uom_map = {u.item_uom_id: u for u in item_uom.objects.filter(item_uom_id__in=uom_ids)}

    lines = []
    for r in raw_items:
        it = item_map.get(int(r['item_id'])) if str(r.get('item_id') or '').isdigit() else None
        name = _clean(r.get('item_name'), 200) or (it.item_name if it else '')
        qty = _f(r.get('qty'))
        if not name or qty <= 0:
            continue
        uom = uom_map.get(int(r['item_uom_id'])) if str(r.get('item_uom_id') or '').isdigit() else None
        lines.append({
            'item': it,
            'item_no': it.item_no if it else _clean(r.get('item_no'), 100),
            'item_name': name,
            'item_description': _clean(r.get('item_description'), 300),
            'qty': qty,
            'uom': uom or (it.item_uom_id if it else None),
            'sales_rate': max(_f(r.get('sales_rate')), 0),
            'purchase_rate': _f(it.purchase_price) if it else 0,
            'item_w_dis': _f(r.get('item_w_dis')),
        })
    if not lines:
        return JsonResponse({'status': 'failed', 'msg': 'Add at least one item with quantity.'}, status=400)

    totals = calculate_totals(lines, _f(data.get('gross_dis_amt')), _f(data.get('vat_tax_per')), _f(data.get('other_charge_amt')))

    status = data.get('status') if data.get('status') in STATUS_KEYS else 'pending'
    reg = None
    if str(data.get('reg_id') or '').isdigit():
        reg = in_registrations.objects.filter(reg_id=data['reg_id'], org_id=org_id).first()

    header = {
        'org_id_id': org_id,
        'branch_id': branch,
        'reg_id': reg,
        'customer_name': customer_name,
        'company_name': _clean(data.get('company_name'), 150),
        'attention_to': _clean(data.get('attention_to'), 150),
        'mobile_number': _clean(data.get('mobile_number'), 50),
        'email': _clean(data.get('email'), 100),
        'address': _clean(data.get('address'), 300),
        'subject': _clean(data.get('subject'), 250),
        'reference_no': _clean(data.get('reference_no'), 100),
        'terms_conditions': _clean(data.get('terms_conditions')),
        'remarks': _clean(data.get('remarks'), 300),
        'valid_until': _date(data.get('valid_until')),
        'other_charge_name': _clean(data.get('other_charge_name'), 100),
        'status': status,
        **totals,
    }

    try:
        with transaction.atomic():
            qid = data.get('quotation_id')
            if qid:
                q = quotations.objects.select_for_update().filter(quotation_id=qid).first()
                if not q or not _org_allowed(user, q.org_id_id):
                    return JsonResponse({'status': 'failed', 'msg': 'Quotation not found.'}, status=404)
                if q.is_cancel:
                    return JsonResponse({'status': 'failed', 'msg': 'Cancelled quotation cannot be changed.'}, status=400)
                for k, v in header.items():
                    setattr(q, k, v)
                new_date = _date(data.get('quotation_date'))
                if new_date:
                    q.quotation_date = new_date
                q.ss_modifier = user
                q.save()
                q.quotation_id2quotationdtl.all().delete()
            else:
                q = quotations(**header)
                q.quotation_date = _date(data.get('quotation_date')) or dhaka_today()
                q.ss_creator = user
                q.ss_modifier = user
                q.save()

            for sl, ln in enumerate(lines, 1):
                quotationDtls(
                    quotation_id=q,
                    sl_no=sl,
                    item_id=ln['item'],
                    item_no=ln['item_no'],
                    item_name=ln['item_name'],
                    item_description=ln['item_description'],
                    qty=ln['qty'],
                    item_uom_id=ln['uom'],
                    sales_rate=ln['sales_rate'],
                    purchase_rate=ln['purchase_rate'],
                    item_w_dis=ln['item_w_dis'],
                    gross_dis=ln['gross_dis'],
                    gross_vat_tax=ln['gross_vat_tax'],
                    line_total=ln['line_total'],
                    ss_creator=user,
                    ss_modifier=user,
                ).save()
    except Exception as e:
        return JsonResponse({'status': 'failed', 'msg': f'Save failed: {e}'}, status=500)

    return JsonResponse({
        'status': 'success',
        'msg': f"Quotation {q.quotation_no} {'updated' if data.get('quotation_id') else 'saved'} successfully.",
        'quotation_id': q.quotation_id,
        'quotation_no': q.quotation_no,
        'org_id': q.org_id_id,
    })


@login_required()
@require_POST
def quotation_statusAPI(request):
    """Status change ba cancel (list page theke)."""
    q = quotations.objects.filter(quotation_id=request.POST.get('quotation_id')).first()
    if not q or not _org_allowed(request.user, q.org_id_id):
        return JsonResponse({'status': 'failed', 'msg': 'Quotation not found.'}, status=404)

    action = request.POST.get('action')
    if action == 'cancel':
        q.is_cancel = True
        msg = f'Quotation {q.quotation_no} cancelled.'
    elif action == 'restore':
        q.is_cancel = False
        msg = f'Quotation {q.quotation_no} restored.'
    elif action in STATUS_KEYS:
        if q.is_cancel:
            return JsonResponse({'status': 'failed', 'msg': 'Cancelled quotation. Restore it first.'}, status=400)
        q.status = action
        msg = f'Quotation {q.quotation_no} marked as {q.get_status_display()}.'
    else:
        return JsonResponse({'status': 'failed', 'msg': 'Unknown action.'}, status=400)
    q.ss_modifier = request.user
    q.save(update_fields=['is_cancel', 'status'])
    return JsonResponse({'status': 'success', 'msg': msg})


# ================================== print ==================================
@login_required()
def quotation_printAPI(request):
    qid = request.GET.get('id')
    q = None
    if qid:
        q = quotations.objects.select_related('org_id', 'branch_id', 'ss_creator').filter(
            Q(quotation_id=qid) if str(qid).isdigit() else Q(quotation_no=qid)
        ).first()
    if not q or not _org_allowed(request.user, q.org_id_id):
        return render(request, 'quotation/quotation_print.html', {'not_found': True})

    details = list(q.quotation_id2quotationdtl.select_related('item_uom_id').all())
    for d in details:
        d.uom_name = d.item_uom_id.item_uom_name if d.item_uom_id_id else ''
        d.gross_amt = round(d.qty * d.sales_rate, 2)
    has_item_dis = any((d.item_w_dis or 0) > 0 for d in details)

    words = ''
    if q.net_amount and q.net_amount > 0:
        try:
            taka = int(round(q.net_amount, 2))
            paisa = int(round((round(q.net_amount, 2) - taka) * 100))
            words = f"{num2words(taka, lang='en_IN').title()} Taka"
            if paisa:
                words += f" And {num2words(paisa, lang='en_IN').title()} Paisa"
            words += ' Only'
        except Exception:
            words = ''

    context = {
        'q': q,
        'details': details,
        'has_item_dis': has_item_dis,
        'sub_total': round((q.total_amount or 0) - (q.item_dis_amt or 0), 2),
        'amount_words': words,
    }

    # TBOX print template (paper, letterhead, footer, pad space): Print Settings > Select Bill Receipt
    # Quotation er body nijer, tai design sob somoy 'old' (New Receipt er converter receipt er jonno)
    try:
        cfg = receipt_layouts.resolve(q.org_id_id, 'receipt', request.GET.get('layout'))
        opts = receipt_layouts.choices(q.org_id_id)
    except Exception:
        cfg = dict(receipt_layouts.PRESETS['classic']['config'], paper_w=210, paper_h=297,
                   key='preset:classic', name='Classic', doc='receipt')
        opts = []
    cfg['style'] = 'old'
    context['tbr_layout_json'] = _script_json(cfg)
    context['tbr_choices_json'] = _script_json(opts)
    return render(request, 'quotation/quotation_print.html', context)
