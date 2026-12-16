"""
Double submit guard for "save" views that create a new document and move stock at once
(new GRN with approve, new bill, new transfer ...). A row lock cannot help there because the
document does not exist yet, so a double click / Enter twice used to create 2 documents = 2x stock.

@block_double_submit() on such a view: the same user posting the same form data to the same URL
again within `window` seconds gets an error instead of a second document. A failed save does not
block a retry (the key is dropped again when the view did not answer success).
"""
import hashlib
import json
from datetime import timedelta
from functools import wraps

from django.db import DatabaseError, IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone

from stock_list.models import form_submit_guard

MSG = 'Ei form ta ekhoni submit hoyeche (double click). Ekbar e jothesto, list check korun.'


def _key(request):
    ctype = (request.content_type or '').lower()
    if ctype.startswith('multipart/') or ctype.startswith('application/x-www-form-urlencoded'):
        items = sorted((k, v) for k, v in request.POST.lists() if k != 'csrfmiddlewaretoken')
        payload = json.dumps(items, default=str)
    else:
        payload = request.body.decode('utf-8', 'replace')
    uid = getattr(request.user, 'pk', None)
    raw = f'{uid}|{request.path}|{payload}'
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _is_success(response):
    try:
        data = json.loads(response.content.decode('utf-8'))
    except Exception:
        return 200 <= getattr(response, 'status_code', 500) < 400
    if not isinstance(data, dict):
        return True
    if data.get('success') is True or data.get('status') == 'success':
        return True
    if data.get('success') is False or data.get('status') in ('failed', 'error'):
        return False
    return 'msg' in data and 'errmsg' not in data and getattr(response, 'status_code', 200) < 400


def _duplicate():
    return JsonResponse({'success': False, 'status': 'failed', 'errmsg': MSG, 'msg': MSG})


def block_double_submit(window=15):
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method != 'POST':
                return view(request, *args, **kwargs)
            try:
                key = _key(request)
            except Exception:
                return view(request, *args, **kwargs)  # never block a save because of the guard itself

            now = timezone.now()
            try:
                with transaction.atomic():
                    row, created = form_submit_guard.objects.select_for_update().get_or_create(
                        key=key, defaults={'created_on': now})
                    if not created:
                        if now - row.created_on < timedelta(seconds=window):
                            return _duplicate()
                        row.created_on = now
                        row.save(update_fields=['created_on'])
            except IntegrityError:
                return _duplicate()  # the other click inserted the same key at the same moment
            except DatabaseError:
                # table not there yet (migrate not run) or DB hiccup: never block the save because of the guard
                return view(request, *args, **kwargs)

            ok = False
            try:
                response = view(request, *args, **kwargs)
                ok = _is_success(response)
                return response
            finally:
                try:
                    if not ok:
                        form_submit_guard.objects.filter(key=key).delete()
                    elif now.second % 10 == 0:
                        form_submit_guard.objects.filter(created_on__lt=now - timedelta(days=1)).delete()
                except DatabaseError:
                    pass
        return wrapper
    return deco
