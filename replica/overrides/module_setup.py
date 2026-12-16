from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from module_setup.models import module_list, module_type, feature_list


@login_required()
def module_feature_setup(request):
    """Main er Module & Feature Setup page (same template), kintu shudhu "Replica?" tick deya feature,
    ar je module/type e oi feature ache shegulo."""
    feature = feature_list.objects.filter(feature_id2replica_flag__isnull=False)
    module_ids = feature.values_list('module_id', flat=True)
    type_ids = feature.values_list('type_id', flat=True)
    context = {
        'list': module_list.objects.filter(module_id__in=module_ids),
        'Mtype': module_type.objects.filter(type_id__in=type_ids),
        'feature': feature,
    }
    return render(request, 'module_setup/module_setup.html', context)
