import json

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse, HttpResponseForbidden, Http404, HttpResponseRedirect
from django.middleware.csrf import CsrfViewMiddleware
from django.urls import resolve, Resolver404
from django.views.decorators.csrf import csrf_exempt
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST, require_GET

from module_setup.models import feature_list
from user_auth import views as auth_views
from .access import SESSION_KEY, is_replica, user_has_page
from .models import replica_access, replica_feature
from .nav import save_replica_navbar_json_for_user
from .router import PREFIX, is_prefixed
from .tab import replica_tab_context

User = get_user_model()


# ---------------- login ----------------
@ensure_csrf_cookie
def replica_login_page(request):
    return render(request, 'replica/login.html')


def replica_login_submit(request):
    # main login er function shudhu call kora hoy (password, org, expiry, service charge check same)
    response = auth_views.user_loginAPI(request)
    try:
        data = json.loads(response.content)
    except (ValueError, AttributeError):
        return response

    if data.get('success') and request.user.is_authenticated:
        request.session[SESSION_KEY] = True
        save_replica_navbar_json_for_user(request.user)
        return JsonResponse(dict(data, redirect_url=PREFIX + '/'))
    return response


# ---------------- /rep/v2/<main url> router ----------------
@csrf_exempt  # niche main view er moto kore CSRF check kora hoy
def replica_router(request, rest):
    if not request.user.is_authenticated:
        # session time out/ logout: replica login page e pathano
        return redirect('replica_login')
    if not is_replica(request):
        # main login er session: same page main URL e (method thik rekhe)
        target = '/' + rest
        qs = request.META.get('QUERY_STRING', '')
        return HttpResponseRedirect(target + ('?' + qs if qs else ''), status=307)

    target = '/' + rest
    if is_prefixed(target):
        raise Http404()
    try:
        match = resolve(target)
    except Resolver404:
        raise Http404()
    if match.func is replica_router:
        raise Http404()

    # main view csrf_exempt na hole, main e jemon CSRF check hoy temon
    rejected = CsrfViewMiddleware(lambda r: None).process_view(request, match.func, match.args, match.kwargs)
    if rejected is not None:
        return rejected

    request.resolver_match = match
    from .overrides import get_override
    view = get_override(match) or match.func
    return view(request, *match.args, **match.kwargs)


# ---------------- Replica Access tab (User Setup) ----------------
def _can_manage_access(request):
    return (request.user.is_authenticated and not is_replica(request)
            and user_has_page(request.user, '/user_setup/'))


@login_required
@require_GET
def access_tab(request):
    if not _can_manage_access(request):
        return HttpResponseForbidden('')
    user_id = request.GET.get('user_id', '')
    if not user_id.isnumeric():
        return HttpResponseForbidden('')
    target = get_object_or_404(User, pk=int(user_id))
    return render(request, 'replica/access_tab.html', replica_tab_context(target))


@login_required
@require_POST
def save_replica_access(request):
    if not _can_manage_access(request):
        return JsonResponse({'success': False, 'errmsg': 'Permission denied.'}, status=403)

    user_id = request.POST.get('user_id', '')
    if not user_id.isnumeric():
        return JsonResponse({'success': False, 'errmsg': 'User not found.'})
    target = get_object_or_404(User, pk=int(user_id))

    ids = [i for i in request.POST.getlist('replica_feature_id[]') if i.isnumeric()]
    valid_ids = list(feature_list.objects.filter(feature_id__in=ids, feature_id2replica_flag__isnull=False)
                     .values_list('feature_id', flat=True))

    with transaction.atomic():
        replica_access.objects.filter(user_id=target).delete()
        replica_access.objects.bulk_create([
            replica_access(user_id=target, feature_id_id=fid, is_active=True, ss_creator=request.user)
            for fid in valid_ids
        ])
    save_replica_navbar_json_for_user(target)
    return JsonResponse({'success': True, 'msg': 'Replica Access Saved.'})


# ---------------- "Replica?" tick (Module & Feature Setup) ----------------
@login_required
@require_POST
def set_feature_flag(request):
    if is_replica(request) or not user_has_page(request.user, '/module_feature_setup/'):
        return JsonResponse({'success': False, 'errmsg': 'Permission denied.'}, status=403)

    fid = request.POST.get('feature_id', '')
    if not fid.isnumeric():
        return JsonResponse({'success': False, 'errmsg': 'Feature age save korun.'})
    feature = get_object_or_404(feature_list, pk=int(fid))

    if request.POST.get('is_replica') == '1':
        replica_feature.objects.get_or_create(feature_id=feature)
    else:
        replica_feature.objects.filter(feature_id=feature).delete()
        replica_access.objects.filter(feature_id=feature).delete()
    return JsonResponse({'success': True, 'msg': 'Replica setting saved.'})
