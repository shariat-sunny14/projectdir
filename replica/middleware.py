"""
Replica er shob middleware. Main app er code bodlay na:
  * ReplicaAccessMiddleware
      - replica login e /rep/v2/ chara kono main URL ashle -> /rep/v2/... e pathay (307, POST o thik thake)
      - Replica Access er baire feature page block
  * ReplicaInjectMiddleware - HTML e chhoto script jog kore
      - login page: lamp e click korle replica login
      - User Access modal: "Replica Access" tab (replica login e na)
      - Module & Feature Setup: "Replica?" tick (replica login e na)
      - replica login er shob page: link/AJAX URL er age /rep/v2/
      - replica theke logout korle replica login e ferot, redirect gulo /rep/v2/ e
    Kono marker na pele kichu kore na, tai main page kokhono bhangbe na.
"""
import json
import re
import time

from django.http import HttpResponseRedirect
from django.template.loader import render_to_string
from django.urls import reverse, resolve, Resolver404

from .access import is_replica, allowed_links_for, user_has_page, _norm
from .router import PREFIX, is_prefixed, should_route, strip_prefix, to_replica
from .state import REPLICA_ACTIVE

_CACHE = {'links': set(), 'at': 0.0}
_TTL = 60  # seconds


def _feature_page_links():
    """Shob active Form feature er page link (60 sec cache)."""
    now = time.time()
    if now - _CACHE['at'] > _TTL:
        from module_setup.models import feature_list
        links = feature_list.objects.filter(is_active=True, feature_type='Form') \
            .values_list('feature_page_link', flat=True)
        _CACHE['links'] = {_norm(l) for l in links if l}
        _CACHE['at'] = now
    return _CACHE['links']


class HttpResponseTemporaryRedirect(HttpResponseRedirect):
    status_code = 307  # method ar body same rekhe redirect


class ReplicaAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and is_replica(request):
            path = request.path

            # 1) /rep/v2/ chara main URL -> /rep/v2/ e pathano
            if not is_prefixed(path) and should_route(path):
                try:
                    resolve(path)
                except Resolver404:
                    pass
                else:
                    qs = request.META.get('QUERY_STRING', '')
                    return HttpResponseTemporaryRedirect(PREFIX + path + ('?' + qs if qs else ''))

            # 2) Replica Access er baire feature page block
            real = _norm(strip_prefix(path))
            if real in _feature_page_links() and real not in allowed_links_for(request):
                return HttpResponseRedirect(PREFIX + '/')

            # 3) ei request e main er button access gulo Replica Access onujayi (access_patch.py)
            token = REPLICA_ACTIVE.set(True)
            try:
                return self.get_response(request)
            finally:
                REPLICA_ACTIVE.reset(token)
        return self.get_response(request)


def _is_html(response):
    return (response.status_code == 200
            and not getattr(response, 'streaming', False)
            and 'text/html' in response.get('Content-Type', ''))


_HEAD_RE = re.compile(r'<head[^>]*>', re.I)


def _insert(response, snippet, at_head=False):
    charset = response.charset or 'utf-8'
    content = response.content.decode(charset)
    m = _HEAD_RE.search(content) if at_head else None
    if m:
        content = content[:m.end()] + snippet + content[m.end():]
    elif '</body>' in content:
        idx = content.rfind('</body>')
        content = content[:idx] + snippet + content[idx:]
    else:
        content = snippet + content if at_head else content + snippet
    response.content = content.encode(charset)
    if response.has_header('Content-Length'):
        response['Content-Length'] = str(len(response.content))


class ReplicaInjectMiddleware:
    LOGIN_PATH = '/accounts/login/'
    LOGOUT_PATH = '/user/logout/'
    ACCESS_PATH = '/access_manage/'
    FEATURE_PATH = '/feature_manage/'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        replica_before = is_replica(request)

        response = self.get_response(request)

        try:
            if replica_before and path == self.LOGOUT_PATH and response.status_code in (301, 302):
                response['Location'] = reverse('replica_login')
            elif replica_before and is_replica(request):
                self._replica_response(request, response)
            elif request.method == 'GET' and _is_html(response):
                self._inject_main(request, path, response)
        except Exception:
            # replica er kono shomossha main page ke jeno na bhange
            pass
        return response

    # ---------- replica login er response ----------
    def _replica_response(self, request, response):
        if response.status_code in (301, 302, 303, 307, 308) and response.has_header('Location'):
            response['Location'] = to_replica(response['Location'])
        elif _is_html(response):
            from .notifications import hidden_tables
            _insert(response, render_to_string('replica/inject_replica_urls.html',
                                               {'prefix': PREFIX,
                                                'hidden_tables': json.dumps(hidden_tables(request.user))}), at_head=True)

    # ---------- main login er response ----------
    def _inject_main(self, request, path, response):
        if path == self.LOGIN_PATH:
            if b'id="lamp"' in response.content:
                _insert(response, render_to_string('replica/inject_login_lamp.html'))
            return

        user = getattr(request, 'user', None)
        if user is None or not user.is_authenticated:
            return

        if path == self.ACCESS_PATH and b'id="access-store-tab"' in response.content:
            if user_has_page(user, '/user_setup/'):
                _insert(response, render_to_string('replica/inject_access_tab.html', request=request))
        elif path == self.FEATURE_PATH and b'id="feature_status"' in response.content:
            if user_has_page(user, '/module_feature_setup/'):
                from .models import replica_feature
                fid = request.GET.get('feature_id', '')
                flagged = fid.isnumeric() and replica_feature.objects.filter(feature_id_id=int(fid)).exists()
                _insert(response, render_to_string('replica/inject_feature_flag.html',
                                                   {'feature_id': fid if fid.isnumeric() else '',
                                                    'flagged': flagged}, request=request))
