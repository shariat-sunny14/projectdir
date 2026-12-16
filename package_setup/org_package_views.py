"""
Organization Package Manager
----------------------------
Security Services menu theke super admin ekhane prottek organization er jonno
kon package use hobe seta select / change / activate / deactivate korte pare.
Prottek change organization_package_log e save hoy (ke, kokhon, ki).

Data rule (existing data er sathe mil rekhe):
  * ekta org er "current package" = organization_package row jar is_active=True
  * ek org er ek somoy ekta-i active row thakbe; change korle purono ta inactive hoy
  * organization_package.save() nijei in_apps_templates (billing templates) sync kore
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from organizations.models import organizationlst
from user_auth.models import IsCustomerDataLoaded
from user_setup.models import access_list

from .models import organization_package, organization_package_log, package_list

FEATURE_LINK = '/org_package_manager/'

STORE_TYPE_LABELS = (
    ('is_board', 'Board Store'),
    ('is_pharmacy', 'Pharmacy'),
    ('is_grocery', 'Grocery'),
    ('is_sanitary', 'Sanitary'),
)


# ------------------------------------------------------------------ helpers
def _can_manage(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return access_list.objects.filter(
        user_id=user, feature_id__feature_page_link=FEATURE_LINK).exists()


def _store_type(pkg):
    if not pkg:
        return None
    for flag, label in STORE_TYPE_LABELS:
        if getattr(pkg, flag, False):
            return label
    return None


def _user_label(user):
    if not user:
        return None
    full = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return full or user.username


def _safe_deactivate(row, user):
    """row ke inactive kore. (org, package, False) unique howay age theke same
    inactive duplicate thakle sheta muche fela hoy (history log e thake)."""
    organization_package.objects.filter(
        org=row.org, package=row.package, is_active=False).exclude(pk=row.pk).delete()
    row.is_active = False
    row.ss_modifier = user
    row.save()


def _mark_package_booked(org, user):
    data_loaded, _ = IsCustomerDataLoaded.objects.get_or_create(
        org_id=org, defaults={'ss_creator': user, 'ss_modifier': user})
    if not data_loaded.is_package_booked:
        data_loaded.is_package_booked = True
        data_loaded.ss_modifier = user
        data_loaded.save()


def _set_package(org, package, user):
    """org er current package `package` kore dey. Return: ager active package (ba None)."""
    active_rows = list(organization_package.objects.filter(
        org=org, is_active=True).select_related('package').order_by('-ss_modified_on'))
    old_package = active_rows[0].package if active_rows else None

    for row in active_rows:
        if row.package_id != package.pk:
            _safe_deactivate(row, user)

    target = organization_package.objects.filter(org=org, package=package, is_active=True).first()
    if target is None:
        target = organization_package.objects.filter(
            org=org, package=package, is_active=False).order_by('-ss_modified_on').first()
        if target is not None:
            target.is_active = True
    if target is None:
        target = organization_package(org=org, package=package, is_active=True)
        target.ss_creator = user
    target.ss_modifier = user
    target.save()  # -> sync_in_apps_templates()

    _mark_package_booked(org, user)
    return old_package


def _log(org, action, user, old_package=None, new_package=None, note=''):
    organization_package_log.objects.create(
        org=org, action=action, old_package=old_package, new_package=new_package,
        note=(note or '').strip()[:255] or None, ss_creator=user)


# ------------------------------------------------------------------ page
@login_required
def org_package_manager(request):
    if not _can_manage(request.user):
        return HttpResponseForbidden("এই পেজে আপনার access নেই (Organization Package).")

    packages = list(package_list.objects.all().order_by('package_name'))
    pkg_by_id = {p.pk: p for p in packages}

    all_rows = organization_package.objects.select_related('ss_modifier', 'ss_creator') \
        .order_by('-ss_modified_on')
    rows_by_org = {}
    for r in all_rows:
        rows_by_org.setdefault(r.org_id, []).append(r)

    orgs = organizationlst.objects.all().order_by('org_name')
    org_data = []
    stats = {'total': 0, 'active': 0, 'inactive': 0, 'none': 0}
    pkg_counts = {}
    for org in orgs:
        rows = rows_by_org.get(org.org_id, [])
        active = [r for r in rows if r.is_active]
        current_row = active[0] if active else (rows[0] if rows else None)
        pkg = pkg_by_id.get(current_row.package_id) if current_row else None
        if active:
            status = 'active'
            pkg_counts[pkg.pk if pkg else None] = pkg_counts.get(pkg.pk if pkg else None, 0) + 1
        elif rows:
            status = 'inactive'
        else:
            status = 'none'
        stats['total'] += 1
        stats[status] += 1
        org_data.append({
            'org': org,
            'package': pkg,
            'store_type': _store_type(pkg),
            'status': status,
            'multi_active': len(active) > 1,
            'modified_by': _user_label(current_row.ss_modifier or current_row.ss_creator) if current_row else None,
            'modified_on': current_row.ss_modified_on if current_row else None,
        })

    package_cards = [{
        'id': p.pk,
        'name': p.package_name or f'Package {p.pk}',
        'code': p.package_code or '',
        'store_type': _store_type(p) or '',
        'net_total': str(p.net_total_fee),
        'is_active': p.is_active,
        'orgs_using': pkg_counts.get(p.pk, 0),
    } for p in packages]

    recent_logs = organization_package_log.objects.select_related(
        'org', 'old_package', 'new_package', 'ss_creator')[:15]

    context = {
        'org_data': org_data,
        'packages': packages,
        'package_cards': package_cards,
        'stats': stats,
        'recent_logs': [{
            'log': l, 'by': _user_label(l.ss_creator),
        } for l in recent_logs],
    }
    return render(request, 'package_setup/org_package_manager.html', context)


# ------------------------------------------------------------------ actions
@login_required
@require_POST
def org_package_assign(request):
    if not _can_manage(request.user):
        return HttpResponseForbidden("Access নেই")

    org = get_object_or_404(organizationlst, org_id=request.POST.get('org_id') or 0)
    package = get_object_or_404(package_list, package_id=request.POST.get('package_id') or 0)
    note = request.POST.get('note', '')

    current = organization_package.objects.filter(org=org, is_active=True).values_list('package_id', flat=True)
    if list(current) == [package.pk]:
        messages.info(request, f"{org.org_name} আগে থেকেই '{package.package_name}' প্যাকেজ ব্যবহার করছে।")
        return redirect('package_setup:org_package_manager')

    with transaction.atomic():
        old_package = _set_package(org, package, request.user)
        _log(org, 'change' if old_package else 'assign', request.user,
             old_package=old_package, new_package=package, note=note)

    if old_package:
        messages.success(request, f"{org.org_name}: '{old_package.package_name}' থেকে '{package.package_name}' এ পরিবর্তন করা হয়েছে।")
    else:
        messages.success(request, f"{org.org_name}: '{package.package_name}' প্যাকেজ assign করা হয়েছে।")
    return redirect('package_setup:org_package_manager')


@login_required
@require_POST
def org_package_toggle(request):
    if not _can_manage(request.user):
        return HttpResponseForbidden("Access নেই")

    org = get_object_or_404(organizationlst, org_id=request.POST.get('org_id') or 0)
    note = request.POST.get('note', '')

    with transaction.atomic():
        active_rows = list(organization_package.objects.select_for_update().filter(
            org=org, is_active=True).select_related('package'))
        if active_rows:
            pkg = active_rows[0].package
            for row in active_rows:
                _safe_deactivate(row, request.user)
            _log(org, 'deactivate', request.user, old_package=pkg, note=note)
            messages.warning(request, f"{org.org_name} এর প্যাকেজ '{pkg.package_name if pkg else '-'}' deactivate করা হয়েছে।")
        else:
            last = organization_package.objects.filter(org=org, package__isnull=False) \
                .select_related('package').order_by('-ss_modified_on').first()
            if last is None:
                messages.error(request, f"{org.org_name} এর কোনো প্যাকেজ নেই — আগে একটি প্যাকেজ assign করুন।")
                return redirect('package_setup:org_package_manager')
            _set_package(org, last.package, request.user)
            _log(org, 'activate', request.user, new_package=last.package, note=note)
            messages.success(request, f"{org.org_name} এর প্যাকেজ '{last.package.package_name}' আবার activate করা হয়েছে।")

    return redirect('package_setup:org_package_manager')


@login_required
def org_package_history(request, org_id):
    if not _can_manage(request.user):
        return JsonResponse({'success': False, 'errmsg': 'Access নেই'}, status=403)

    org = get_object_or_404(organizationlst, org_id=org_id)

    def fmt(dt):
        return timezone.localtime(dt).strftime('%d %b %Y, %I:%M %p') if dt else ''

    logs = organization_package_log.objects.filter(org=org) \
        .select_related('old_package', 'new_package', 'ss_creator')[:100]
    records = organization_package.objects.filter(org=org) \
        .select_related('package', 'ss_creator', 'ss_modifier').order_by('-ss_modified_on')

    return JsonResponse({
        'success': True,
        'org_name': org.org_name or str(org.org_id),
        'logs': [{
            'action': l.action,
            'action_label': l.get_action_display(),
            'old_package': l.old_package.package_name if l.old_package else None,
            'new_package': l.new_package.package_name if l.new_package else None,
            'note': l.note or '',
            'by': _user_label(l.ss_creator) or '-',
            'on': fmt(l.ss_created_on),
        } for l in logs],
        'records': [{
            'package': r.package.package_name if r.package else '-',
            'is_active': r.is_active,
            'created_by': _user_label(r.ss_creator) or '-',
            'created_on': fmt(r.ss_created_on),
            'modified_by': _user_label(r.ss_modifier) or '-',
            'modified_on': fmt(r.ss_modified_on),
        } for r in records],
    })
