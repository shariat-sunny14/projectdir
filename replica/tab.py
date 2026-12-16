from collections import OrderedDict

from .access import replica_flag_features
from .models import replica_access


def replica_tab_context(target_user):
    """User Access modal er "Replica Access" tab er data: module > type > features."""
    qs = replica_flag_features().filter(module_id__is_active=True, type_id__is_active=True) \
        .select_related('module_id', 'type_id') \
        .order_by('module_id', 'type_id', 'serial_no', 'feature_id')

    groups = OrderedDict()
    for f in qs:
        m = groups.setdefault(f.module_id.module_id, {'module_name': f.module_id.module_name, 'types': OrderedDict()})
        m['types'].setdefault(f.type_id.type_name, []).append(f)

    checked = list(replica_access.objects.filter(user_id=target_user, is_active=True)
                   .values_list('feature_id', flat=True))
    return {
        'target_user': target_user,
        'replica_groups': [
            {'module_name': m['module_name'],
             'types': [{'type_name': k, 'features': v} for k, v in m['types'].items()]}
            for m in groups.values()
        ],
        'replica_access_features': checked,
    }
