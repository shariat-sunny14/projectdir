"""
Replica login e User Setup > Access modal.
Main er same template, kintu:
  * shudhu "Replica?" tick deya feature dekhay
  * tick gulo user er Replica Access (replica_access table) theke
  * Save korle shudhu replica_access bodlay, main er access_list e haat dey na
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404

from module_setup.models import module_list, module_type, feature_list
from package_setup.models import organization_package, package_feature
from ..models import replica_access
from ..nav import save_replica_navbar_json_for_user

User = get_user_model()


def _allowed_feature_ids(target):
    """Main er moto: superuser na hole org er package er feature gulo."""
    if target.is_superuser:
        return None
    org_package = organization_package.objects.filter(
        org_id=target.org_id, is_active=True).select_related('package').first()
    if org_package and org_package.package_id:
        return list(package_feature.objects.filter(
            package_id=org_package.package_id, is_active=True).values_list('feature_id', flat=True))
    return []


@login_required()
def user_access_manage(request):
    access = {}
    access_features = []
    feature_qs = feature_list.objects.filter(is_active=True, feature_id2replica_flag__isnull=False)

    user_id = request.GET.get('user_id', '')
    if user_id.isnumeric() and int(user_id) > 0:
        access = User.objects.filter(user_id=user_id).first()
        if access:
            access_features = list(replica_access.objects.filter(
                user_id=access, is_active=True).values_list('feature_id', flat=True))
            allowed = _allowed_feature_ids(access)
            if allowed is not None:
                feature_qs = feature_qs.filter(feature_id__in=allowed)

    module_ids = feature_qs.values_list('module_id', flat=True)
    type_ids = feature_qs.values_list('type_id', flat=True)
    type_qs = module_type.objects.filter(is_active=True, type_id__in=type_ids)
    module_qs = module_list.objects.filter(is_active=True, module_id__in=module_ids)

    module_data = module_qs.prefetch_related(
        Prefetch('module_id2moduletype',
                 queryset=type_qs.prefetch_related(Prefetch('type_id2feature_list', queryset=feature_qs))),
        'ss_creator',
    ).all()

    context = {
        'access': access,
        'module_data': module_data,
        'access_features': access_features,
    }
    return render(request, 'user_list/user_access.html', context)


@login_required
def save_user_access(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'errmsg': 'Invalid request.'})
    user_id = request.POST.get('user_id', '')
    if not user_id.isnumeric():
        return JsonResponse({'success': False, 'errmsg': 'User not found.'})
    target = get_object_or_404(User, pk=int(user_id))

    # main template e tick deya feature gulo feature_id[] e ashe
    ids = [i for i in request.POST.getlist('feature_id[]') if i.isnumeric()]
    valid_ids = list(feature_list.objects.filter(feature_id__in=ids, feature_id2replica_flag__isnull=False)
                     .values_list('feature_id', flat=True))

    with transaction.atomic():
        replica_access.objects.filter(user_id=target).delete()
        replica_access.objects.bulk_create([
            replica_access(user_id=target, feature_id_id=fid, is_active=True, ss_creator=request.user)
            for fid in valid_ids
        ])
    save_replica_navbar_json_for_user(target)
    return JsonResponse({'success': True, 'msg': 'Successful'})
