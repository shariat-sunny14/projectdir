"""
Digital signature of a user (User Setup > signature button).

* User Setup e protiti user er jonno ekta signature (upload ba draw) save hoy.
* Bill receipt / delivery chalan e je user bill/chalan baniyeche (ss_creator)
  tar signature "SIGNATURE" line er upore dekhay (bill_receipt/js/tbox_receipt.js).

Image ta PNG data-url hishebe DB te thake, tai print, Save PDF (server PDF) ar
AWS e media folder chara-o kaj kore.
"""
import base64
import re
from io import BytesIO

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_POST, require_GET

from .models import user_signature

User = get_user_model()

MAX_W, MAX_H = 600, 220          # stored size (px); printed at max ~16 mm high
MAX_UPLOAD = 5 * 1024 * 1024     # 5 MB


def _can_manage(request, target):
    """superuser: sob user; onno user: shudhu nijer org er user."""
    u = request.user
    if u.is_superuser or u.pk == target.pk:
        return True
    return bool(u.org_id) and u.org_id == target.org_id


def _to_png_data_url(raw_bytes, make_white_transparent=True):
    """Any image -> trimmed, resized PNG data-url (white background becomes transparent)."""
    img = Image.open(BytesIO(raw_bytes))
    img.load()
    img = img.convert('RGBA')

    if make_white_transparent:
        img.putdata([(r, g, b, 0) if (r > 235 and g > 235 and b > 235) else (r, g, b, a)
                     for (r, g, b, a) in img.getdata()])

    bbox = img.getbbox()                     # cut empty space around the signature
    if bbox:
        img = img.crop(bbox)
    img.thumbnail((MAX_W, MAX_H), Image.LANCZOS)

    out = BytesIO()
    img.save(out, format='PNG', optimize=True)
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode('ascii')


def _sign_of(user):
    if not user:
        return ''
    s = user_signature.objects.filter(user_id=user, is_active=True).only('sign_data').first()
    return s.sign_data if s and s.sign_data else ''


# ---------------------------------------------------------------- User Setup modal
@login_required()
@require_GET
def user_signature_modal(request):
    user_id = request.GET.get('user_id', '')
    target = User.objects.filter(pk=int(user_id)).first() if user_id.isnumeric() else None
    if target is None or not _can_manage(request, target):
        return render(request, 'user_list/user_signature.html', {'target': None})
    sign = user_signature.objects.filter(user_id=target).first()
    return render(request, 'user_list/user_signature.html', {'target': target, 'sign': sign})


@login_required()
@require_POST
def save_user_signature(request):
    user_id = request.POST.get('user_id', '')
    if not user_id.isnumeric():
        return JsonResponse({'success': False, 'errmsg': 'User not found.'})
    target = get_object_or_404(User, pk=int(user_id))
    if not _can_manage(request, target):
        return JsonResponse({'success': False, 'errmsg': "You can not change this user's signature."})

    try:
        f = request.FILES.get('sign_file')
        drawn = request.POST.get('sign_drawn', '')
        if f:
            if f.size > MAX_UPLOAD:
                return JsonResponse({'success': False, 'errmsg': 'Image is too big (max 5 MB).'})
            data_url = _to_png_data_url(f.read(), make_white_transparent=True)
        elif drawn:
            m = re.match(r'^data:image/(png|jpeg);base64,(.+)$', drawn, re.S)
            if not m:
                return JsonResponse({'success': False, 'errmsg': 'Invalid signature.'})
            raw = base64.b64decode(m.group(2))
            if len(raw) > MAX_UPLOAD:
                return JsonResponse({'success': False, 'errmsg': 'Signature is too big.'})
            data_url = _to_png_data_url(raw, make_white_transparent=False)
        else:
            return JsonResponse({'success': False, 'errmsg': 'Upload or draw a signature first.'})
    except Exception:
        return JsonResponse({'success': False, 'errmsg': 'Could not read this image. Use PNG / JPG.'})

    sign, created = user_signature.objects.get_or_create(user_id=target, defaults={'ss_creator': request.user})
    sign.sign_data = data_url
    sign.is_active = True
    sign.ss_modifier = request.user
    sign.save()
    return JsonResponse({'success': True, 'msg': 'Signature saved', 'sign': data_url})


@login_required()
@require_POST
def delete_user_signature(request):
    user_id = request.POST.get('user_id', '')
    if not user_id.isnumeric():
        return JsonResponse({'success': False, 'errmsg': 'User not found.'})
    target = get_object_or_404(User, pk=int(user_id))
    if not _can_manage(request, target):
        return JsonResponse({'success': False, 'errmsg': "You can not change this user's signature."})
    user_signature.objects.filter(user_id=target).delete()
    return JsonResponse({'success': True, 'msg': 'Signature removed'})


# ---------------------------------------------------------------- receipt / chalan
@login_required()
@require_GET
def bill_creator_signature(request):
    """
    ?doc=receipt|chalan&code=<data-tbr-code>
    -> je user bill / chalan baniyeche (ss_creator) tar signature,
       ar je user print korche (request.user) tar signature (printer).
    """
    doc = request.GET.get('doc', '')
    code = (request.GET.get('code', '') or '').strip()
    creator, org_id = None, None

    try:
        if code and doc == 'chalan':
            from deliver_chalan.models import delivery_Chalan_list
            if code.isnumeric():
                ch = delivery_Chalan_list.objects.filter(chalan_id=int(code)).select_related('ss_creator').first()
                if ch:
                    creator, org_id = ch.ss_creator, ch.org_id_id
        elif code:
            from item_pos.models import invoice_list
            inv = invoice_list.objects.filter(inv_no=code).select_related('ss_creator').first()
            if inv is None and code.isnumeric():
                inv = invoice_list.objects.filter(inv_id=int(code)).select_related('ss_creator').first()
            if inv:
                creator, org_id = inv.ss_creator, inv.org_id_id
    except Exception:
        creator = None

    # onno org er bill er signature dekhabe na
    u = request.user
    if creator and not u.is_superuser and org_id and u.org_id and int(org_id) != int(u.org_id):
        creator = None

    sign = _sign_of(creator)
    # je user ekhon print korche (signed-in user): creator theke alada hole
    # receipt / chalan e duita block: CREATED BY + PRINTED BY
    printer = {'id': u.pk, 'name': _full_name(u), 'sign': _sign_of(u)}
    return JsonResponse({'success': bool(sign), 'sign': sign, 'name': _full_name(creator),
                         'creator_id': creator.pk if creator else None, 'printer': printer})


def _full_name(user):
    if not user:
        return ''
    return ' '.join(p for p in [user.first_name or '', user.last_name or ''] if p).strip() or (user.username or '')
