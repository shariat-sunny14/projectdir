"""
{% load tbr_branch %}{% tbr_branch_json transaction %}

Bill receipt / delivery chalan letterhead: the BILL's branch info (address, phone,
email, fax, website, hotline, logo) as a small JSON block that tbox_receipt.js
reads. A branch field that is empty keeps the company (organization) value.
"""
import json

from django import template
from django.utils.safestring import mark_safe

register = template.Library()

FIELDS = ('address', 'phone', 'hotline', 'email', 'fax', 'website')


def _get(obj, key):
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _pk(v):
    v = getattr(v, 'pk', v)
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _branch_of(transaction):
    from organizations.models import branchslist

    # a branch already on the object (model instance) / dict
    b = _get(transaction, 'branch_id')
    if isinstance(b, branchslist):
        return b
    if _pk(b):
        return branchslist.objects.filter(branch_id=_pk(b)).first()

    # delivery chalan -> its branch, else its invoice's branch
    chalan_id = _pk(_get(transaction, 'chalan_id'))
    if chalan_id:
        from deliver_chalan.models import delivery_Chalan_list
        ch = delivery_Chalan_list.objects.select_related('branch_id', 'inv_id__branch_id').filter(chalan_id=chalan_id).first()
        if ch is not None:
            if ch.branch_id_id:
                return ch.branch_id
            if ch.inv_id_id and ch.inv_id.branch_id_id:
                return ch.inv_id.branch_id

    # bill receipt -> the invoice's branch
    inv_id = _pk(_get(transaction, 'inv_id'))
    if inv_id:
        from item_pos.models import invoice_list
        inv = invoice_list.objects.select_related('branch_id').filter(inv_id=inv_id).first()
        if inv is not None and inv.branch_id_id:
            return inv.branch_id
    return None


@register.simple_tag
def tbr_branch_json(transaction):
    try:
        b = _branch_of(transaction)
    except Exception:
        b = None
    data = {}
    if b is not None:
        data['branch_name'] = (b.branch_name or '').strip()
        for f in FIELDS:
            v = (getattr(b, f, None) or '').strip()
            if v:
                data[f] = v
        try:
            if b.branch_logo:
                data['branch_logo'] = b.branch_logo.url
        except Exception:
            pass
    txt = json.dumps(data).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return mark_safe('<script type="application/json" class="tbr-branch-data">' + txt + '</script>')
