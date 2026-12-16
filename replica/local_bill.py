"""
Replica login er POS bill: database e SAVE HOY NA, browser er localStorage e thake.

Kivabe:
  1. Replica billing page "Save & Print" korle main er save function (board/ grocery/ pharmacy)
     ekta transaction er bhitore chole, jate receipt/ chalan er hishab main er motoi hoy.
  2. Oi transaction er bhitorei bill er number local number (L...) kora hoy, receipt ar
     delivery chalan (shob item, full qty) render kora hoy - main er template diyei.
  3. Tarpor transaction ROLLBACK: invoice, item, payment, chalan, stock - kichui DB te thake na.
  4. Response e receipt/ chalan er HTML jay; replica page er script (replica/local_bills.html)
     oigulo localStorage e rakhe, ar receipt/ chalan oikhan thekei dekhay/ print kore.

Main login er billing e ei file er kono kaj nai (shudhu /rep/v2/ router theke call hoy).
"""
import json
import logging
import re
from datetime import datetime

from django.db import transaction
from django.http import JsonResponse
from django.test import RequestFactory
from django.urls import resolve
from django.utils import timezone

logger = logging.getLogger(__name__)

# main item_pos/urls.py er save URL name gulo
SAVE_URL_NAMES = {'save_pos_billing', 'save_grocery_store_pos_billing', 'save_pharmacy_pos_bill'}

SEQ_FIELD = '_replica_local_seq'


class _Rollback(Exception):
    """transaction ta rollback korar jonno (kichu DB te jabe na)."""


def _truthy(v):
    return str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _sub_get(request, path, params):
    """Same user/ session diye ekta GET request (receipt/ chalan view call korar jonno)."""
    sub = RequestFactory().get(path, params)
    for k, v in request.META.items():
        if k.startswith('HTTP_') or k in ('REMOTE_ADDR', 'SERVER_NAME', 'SERVER_PORT', 'wsgi.url_scheme'):
            sub.META[k] = v
    if 'CSRF_COOKIE' in request.META:
        sub.META['CSRF_COOKIE'] = request.META['CSRF_COOKIE']
    sub.user = request.user
    sub.session = request.session
    sub.COOKIES = request.COOKIES
    return sub


def _render(request, path, params):
    """Main URL er view (replica copy thakle oita) call kore HTML ferot dey."""
    from .overrides import get_override
    match = resolve(path)
    sub = _sub_get(request, path, params)
    sub.resolver_match = match
    view = get_override(match) or match.func
    resp = view(sub, *match.args, **match.kwargs)
    if hasattr(resp, 'render') and not getattr(resp, 'is_rendered', True):
        resp.render()
    if resp.status_code != 200:
        raise ValueError(f'{path} render hoy nai (status {resp.status_code})')
    html = resp.content.decode(resp.charset or 'utf-8')
    # localStorage e jayga bachate: line er shurur faka jayga bad
    html = re.sub(r'\n[ \t]+', '\n', html)
    html = re.sub(r'\n{2,}', '\n', html)
    return html


def _local_inv_no(invoice, seq):
    """L- + branch no + DDMMYYYY + 4 digit (browser er nijer serial). "-" real bill number e thake na, tai kokhono mile na."""
    from item_pos.invoice_no import inv_no_prefix
    branch_no = invoice.branch_id.branch_no if invoice.branch_id_id else None
    seq = str(seq or '').strip()
    if not seq.isdigit():
        seq = datetime.now().strftime('%H%M%S')  # script na thakle o unique hoy
    return ('L-' + inv_no_prefix(branch_no, invoice.invoice_date) + seq.zfill(4))[:20]


def _make_chalan(invoice, user):
    """Bill er shob item (return chara) full qty te delivery chalan (rollback hobe, stock komena)."""
    from deliver_chalan.models import delivery_Chalan_list, delivery_Chalandtl_list
    from item_pos.models import invoicedtl_list

    chalan = delivery_Chalan_list.objects.create(
        inv_id=invoice, org_id=invoice.org_id, branch_id=invoice.branch_id,
        is_manual_chalan=False, is_created=True, is_update=True,
        is_modified_item=bool(invoice.is_modified_item),
        ss_creator=user, ss_modifier=user,
    )
    for dtl in invoicedtl_list.objects.filter(inv_id=invoice, is_return=False).select_related('item_id', 'store_id'):
        if (dtl.qty or 0) <= 0:
            continue
        delivery_Chalandtl_list.objects.create(
            del_chalan_date=timezone.now(), chalan_id=chalan, invdtl_id=dtl, inv_id=invoice,
            item_id=dtl.item_id, deliver_store=dtl.store_id, deliver_qty=dtl.qty,
            is_extra_item=True, ss_creator=user, ss_modifier=user,
        )
    return chalan


def _summary(invoice):
    """Local bill list e dekhanor jonno chhoto hishab."""
    from item_pos.models import invoicedtl_list, payment_list, rent_others_exps
    items, total, vat, dis = [], 0.0, 0.0, 0.0
    for d in invoicedtl_list.objects.filter(inv_id=invoice).select_related('item_id', 'item_uom_id'):
        qty, rate = float(d.qty or 0), float(d.sales_rate or 0)
        line = qty * rate - float(d.item_w_dis or 0)
        total += line
        vat += float(d.gross_vat_tax or 0)
        dis += float(d.gross_dis or 0)
        items.append({
            'name': d.item_name or (d.item_id.item_name if d.item_id_id else ''),
            'qty': round(qty, 2),
            'uom': d.item_uom_id.item_uom_name if d.item_uom_id_id else '',
            'rate': round(rate, 2),
            'total': round(line, 2),
        })
    carrying = sum(float(c.other_exps_amt or 0) for c in rent_others_exps.objects.filter(inv_id=invoice, is_buyer=True))
    paid = sum(float(p.pay_amt or 0) for p in payment_list.objects.filter(inv_id=invoice, collection_mode='1'))
    net = round(total + vat + carrying - dis, 2)
    return {
        'customer_name': invoice.customer_name or '',
        'mobile_number': invoice.mobile_number or '',
        'items': items,
        'net_total': net,
        'paid': round(paid, 2),
        'due': round(net - paid, 2),
    }


def _refresh_notifications():
    # main save function notification JSON likhe (rollback er age) - ashol DB onujayi abar likhi
    try:
        from user_auth.utils.notification_data_context import save_notification_data_json
        save_notification_data_json()
    except Exception:
        logger.exception('replica local bill: notification json refresh hoy nai')


def local_save_view(main_view):
    """main save view ke wrap kore: bill DB te jay na, receipt/ chalan HTML response e jay."""

    def view(request, *args, **kwargs):
        if request.method != 'POST':
            return main_view(request, *args, **kwargs)

        seq = request.POST.get(SEQ_FIELD, '')
        out = None
        ran_main = False
        try:
            with transaction.atomic():
                ran_main = True
                resp = main_view(request, *args, **kwargs)
                try:
                    data = json.loads(resp.content.decode('utf-8'))
                except Exception:
                    data = None
                if not isinstance(data, dict) or data.get('status') != 'success' or not data.get('invoice_id'):
                    out = resp  # save fail (main er error message same thake)
                    raise _Rollback()

                from item_pos.models import invoice_list
                invoice = invoice_list.objects.select_related('branch_id').get(inv_id=data['invoice_id'])
                real_inv_id = str(invoice.inv_id)
                local_no = _local_inv_no(invoice, seq)
                invoice_list.objects.filter(pk=invoice.pk).update(inv_no=local_no)
                invoice.inv_no = local_no
                org_id = invoice.org_id_id

                receipt_html = _render(request, '/receipt/', {'id': local_no, 'org_id': org_id})

                chalan = _make_chalan(invoice, request.user)
                real_chalan_id = str(chalan.chalan_id)
                local_chalan_no = 'C-' + local_no[2:]
                chalan_path = '/delivery_chalan_modified_items/' if invoice.is_modified_item else '/delivery_chalan/'
                chalan_html = _render(request, chalan_path,
                                      {'id': local_no, 'org_id': org_id, 'chalan_id': chalan.chalan_id})

                # rollback er por ei id gulo real bill/ chalan pabe, tai local copy te local number
                receipt_html = receipt_html.replace(real_inv_id, local_no)
                chalan_html = chalan_html.replace(real_chalan_id, local_chalan_no).replace(real_inv_id, local_no)

                bill = {
                    'inv_no': local_no,
                    'chalan_no': local_chalan_no,
                    'org_id': org_id,
                    'branch_id': invoice.branch_id_id,
                    'created_at': timezone.localtime().strftime('%Y-%m-%d %H:%M:%S'),
                    'seq': seq,
                    'receipt_html': receipt_html,
                    'chalan_html': chalan_html,
                }
                bill.update(_summary(invoice))

                data.update({
                    'invoice_id': local_no,
                    'invoice_no': local_no,
                    'refund_amt': data.get('refund_amt', 0),
                    'is_local_bill': True,
                    'replica_local': bill,
                })
                out = JsonResponse(data)
                raise _Rollback()
        except _Rollback:
            pass
        except Exception as e:
            logger.exception('replica local bill fail')
            out = JsonResponse({'status': 'failed', 'success': False, 'msg': f'Local bill hoy nai: {e}'})
        finally:
            if ran_main:
                _refresh_notifications()
        return out

    view.__name__ = getattr(main_view, '__name__', 'local_save_view')
    return view


# =====================================================================================
# Replica delivery chalan: database e SAVE HOY NA, localStorage e thake (POS bill er motoi).
#   * /manual_delivery_chalan_service/            -> save_manual_delivery_chalan, drafts_manual_delivery_chalan
#   * /edit_update_manual_delivery_chalan/<id>/   -> update_manual_delivery_chalan, update_drafts_manual_delivery_chalan
#   * /update_delivery_chalan/<inv_id>/           -> save_update_delivery_chalan
# Main er save function transaction e chole, chalan copy render hoy, tarpor ROLLBACK.
# Edit page er item delete o rollback (shudhu page theke row jay, DB te kichu bodlay na).
# =====================================================================================
CHALAN_SAVE_NAMES = {
    'save_manual_delivery_chalan', 'drafts_manual_delivery_chalan',
    'update_manual_delivery_chalan', 'update_drafts_manual_delivery_chalan',
    'save_update_delivery_chalan',
}
CHALAN_EDIT_NAMES = {'update_manual_delivery_chalan', 'update_drafts_manual_delivery_chalan'}
CHALAN_DELETE_NAMES = {'delete_manual_chalan_dtls', 'delete_chalan_details_items_wise'}
CHALAN_SEQ_FIELD = '_replica_chalan_seq'


def _local_chalan_no(chalan, seq):
    """LC- + branch no + DDMMYYYY + 4 digit (browser er serial). Real chalan id (shudhu number) er sathe mile na."""
    from item_pos.invoice_no import inv_no_prefix
    branch_no = chalan.branch_id.branch_no if chalan.branch_id_id else None
    seq = str(seq or '').strip()
    if not seq.isdigit():
        seq = datetime.now().strftime('%H%M%S')
    return ('LC-' + inv_no_prefix(branch_no, timezone.localdate()) + seq.zfill(4))[:20]


def _chalan_summary(chalan):
    from deliver_chalan.models import delivery_Chalandtl_list, manual_delivery_info
    rows = list(delivery_Chalandtl_list.objects.filter(chalan_id=chalan).select_related('item_id'))
    customer, mobile = '', ''
    if chalan.is_manual_chalan:
        info = manual_delivery_info.objects.filter(chalan_id=chalan).first()
        if info:
            customer, mobile = info.customer_name or '', info.mobile_number or ''
    elif chalan.inv_id_id:
        customer, mobile = chalan.inv_id.customer_name or '', chalan.inv_id.mobile_number or ''
    return {
        'customer_name': customer,
        'mobile_number': mobile,
        'item_count': len(rows),
        'total_qty': round(sum(float(r.deliver_qty or 0) for r in rows), 2),
        'items': [{'name': r.item_id.item_name if r.item_id_id else '', 'qty': round(float(r.deliver_qty or 0), 2)}
                  for r in rows],
    }


def local_chalan_save_view(main_view, url_name):
    """chalan save view ke wrap kore: DB te kichu thake na, chalan copy er HTML response e jay."""

    def view(request, *args, **kwargs):
        if request.method != 'POST':
            return main_view(request, *args, **kwargs)

        seq = request.POST.get(CHALAN_SEQ_FIELD, '')
        out = None
        ran_main = False
        try:
            with transaction.atomic():
                ran_main = True
                resp = main_view(request, *args, **kwargs)
                try:
                    data = json.loads(resp.content.decode('utf-8'))
                except Exception:
                    data = None
                if not isinstance(data, dict) or data.get('status') != 'success' or not data.get('chalan_id'):
                    out = resp  # save fail (main er error message same thake)
                    raise _Rollback()

                from deliver_chalan.models import delivery_Chalan_list
                chalan = delivery_Chalan_list.objects.select_related('branch_id', 'inv_id').get(chalan_id=data['chalan_id'])
                real_id = str(chalan.chalan_id)
                is_edit = url_name in CHALAN_EDIT_NAMES
                local_no = _local_chalan_no(chalan, seq)
                org_id = chalan.org_id_id or request.POST.get('org_id') or request.POST.get('org') or ''

                pages = {}
                if url_name == 'save_update_delivery_chalan':
                    inv_id = str(data.get('inv_id') or chalan.inv_id_id or '')
                    params = {'id': inv_id, 'chalan_id': real_id, 'org_id': org_id}
                    pages['chalan'] = _render(request, '/delivery_chalan/', params)
                    if data.get('is_modified'):
                        pages['modified'] = _render(request, '/delivery_chalan_modified_items/', params)
                    if data.get('has_pasting'):
                        pages['pasting'] = _render(request, '/pasting_delivery_chalan/', params)
                else:
                    pages['manual'] = _render(request, '/manual_delivery_chalan_receipts/',
                                              {'id': real_id, 'org_id': org_id})

                # notun chalan er id rollback er por real chalan pabe, tai copy te local number.
                # edit e chalan ta DB te agei ache, tar id thakbe.
                if not is_edit:
                    pages = {k: v.replace(real_id, local_no) for k, v in pages.items()}

                inv = chalan.inv_id if chalan.inv_id_id else None
                record = {
                    'chalan_no': local_no,
                    'edit_of': real_id if is_edit else '',
                    'is_draft': 'draft' in url_name,
                    'is_manual': bool(chalan.is_manual_chalan),
                    'inv_no': (inv.inv_no or str(inv.inv_id)) if inv else '',
                    'org_id': org_id,
                    'created_at': timezone.localtime().strftime('%Y-%m-%d %H:%M:%S'),
                    'seq': seq,
                    'pages': pages,
                }
                record.update(_chalan_summary(chalan))

                data.update({
                    'chalan_id': local_no,
                    'is_local_chalan': True,
                    'replica_local_chalan': record,
                })
                out = JsonResponse(data)
                raise _Rollback()
        except _Rollback:
            pass
        except Exception as e:
            logger.exception('replica local chalan fail')
            out = JsonResponse({'status': 'failed', 'success': False,
                                'msg': f'Local chalan hoy nai: {e}', 'errmsg': f'Local chalan hoy nai: {e}'})
        finally:
            if ran_main:
                _refresh_notifications()
        return out

    view.__name__ = getattr(main_view, '__name__', 'local_chalan_save_view')
    return view


def local_rollback_view(main_view):
    """Edit page er item delete: main function chole kintu rollback - DB te kichu bodlay na."""

    def view(request, *args, **kwargs):
        out = None
        try:
            with transaction.atomic():
                out = main_view(request, *args, **kwargs)
                raise _Rollback()
        except _Rollback:
            pass
        finally:
            _refresh_notifications()
        return out  # main er message same thake

    view.__name__ = getattr(main_view, '__name__', 'local_rollback_view')
    return view


# ---------------- replica theke kono kichu delete hobe na ----------------
_DELETE_WORDS = ('delete', 'remove')


def is_delete_url(match):
    """URL er name ba path e delete/ remove thakle (jemon delete_fav_item, delete_expenses_bill ...)."""
    text = ' '.join(str(x or '') for x in (match.url_name, getattr(match, 'route', ''), getattr(match.func, '__name__', ''))).lower()
    return any(w in text for w in _DELETE_WORDS)


def no_delete_view(view_func):
    """Baki shob view: HTTP DELETE request hole rollback (DB theke kichu muchbe na), na hole jemon chilo."""
    rollback = local_rollback_view(view_func)

    def view(request, *args, **kwargs):
        if request.method == 'DELETE':
            return rollback(request, *args, **kwargs)
        return view_func(request, *args, **kwargs)

    view.__name__ = getattr(view_func, '__name__', 'no_delete_view')
    return view


# =====================================================================================
# Replica: Cancel/ Due Coll./ Refund (/due_refund_cancel_services/) er 4 tab
#   Invoice Cancel, Item Wise Invoice Cancel, Refund, Due Collection
# Main er function transaction e chole, oi invoice er notun receipt render hoy, tarpor ROLLBACK.
# Database e kichu save/ cancel hoy na; record ar receipt browser er localStorage e thake.
# =====================================================================================
ACTION_URLS = {
    # url name: (kaj, invoice no er POST field)
    'save_due_ollection_amount': ('due_collection', 'dueRef_searchID'),
    'save_refund_amount': ('refund', 'refAmt_searchID'),
    'board_invoice_cancel_api': ('invoice_cancel', 'can_searchID'),
    'allcancel_invoice_details': ('invoice_cancel', 'can_searchID'),
    'board_save_item_wise_inv_cancel_api': ('item_cancel', 'searchID'),
    'update_item_wise_invoice_details': ('item_cancel', 'searchID'),
}

_AMOUNT_FIELDS = ('total_payment_amt', 'total_payment_amt_ref')


def _ok(data):
    return isinstance(data, dict) and (data.get('success') is True or data.get('status') == 'success')


def local_action_view(main_view, url_name):
    action, inv_field = ACTION_URLS[url_name]

    def view(request, *args, **kwargs):
        if request.method != 'POST':
            return main_view(request, *args, **kwargs)
        out = None
        ran_main = False
        try:
            with transaction.atomic():
                ran_main = True
                resp = main_view(request, *args, **kwargs)
                out = resp
                try:
                    data = json.loads(resp.content.decode('utf-8'))
                except Exception:
                    data = None
                if not _ok(data):
                    raise _Rollback()

                from item_pos.invoice_no import resolve_invoice_pk
                from item_pos.models import invoice_list
                typed = request.POST.get(inv_field, '')
                inv = invoice_list.objects.filter(inv_id=resolve_invoice_pk(typed)).first()
                receipt_html = ''
                if inv is not None:
                    try:
                        receipt_html = _render(request, '/receipt/', {'id': inv.inv_no or inv.inv_id, 'org_id': inv.org_id_id})
                    except Exception:
                        logger.exception('replica local action: receipt render hoy nai')
                amount = ''
                for f in _AMOUNT_FIELDS:
                    if request.POST.get(f):
                        amount = request.POST.get(f)
                        break
                now = timezone.localtime()
                record = {
                    'local_id': 'LT-' + now.strftime('%Y%m%d%H%M%S%f'),
                    'action': action,
                    'typed_no': typed,
                    'inv_no': (inv.inv_no if inv else '') or typed,
                    'inv_id': inv.inv_id if inv else '',
                    'org_id': inv.org_id_id if inv else '',
                    'customer_name': (inv.customer_name if inv else '') or '',
                    'amount': amount,
                    'created_at': now.strftime('%Y-%m-%d %H:%M:%S'),
                    'receipt_html': receipt_html,
                }
                data['replica_local_action'] = record
                out = JsonResponse(data)
                raise _Rollback()
        except _Rollback:
            pass
        except Exception as e:
            logger.exception('replica local action fail')
            out = JsonResponse({'status': 'failed', 'success': False, 'msg': str(e), 'errmsg': str(e)})
        finally:
            if ran_main:
                _refresh_notifications()
        return out

    view.__name__ = getattr(main_view, '__name__', 'local_action_view')
    return view
