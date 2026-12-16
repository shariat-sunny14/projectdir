import json
import os

from django.conf import settings

from .access import replica_features
from .router import to_replica


def replica_nav_path(user):
    return os.path.join(settings.BASE_DIR, 'user_nav_data', f'user_navbar_replica_{user.user_id}.json')


def build_replica_grouped_data(user):
    """Normal navbar er moto same format, kintu shudhu replica access er Form feature."""
    grouped = {}
    for feature in replica_features(user).filter(feature_type='Form').order_by('module_id', 'type_id', 'serial_no', 'feature_id'):
        module, type_ = feature.module_id, feature.type_id
        if not module or not type_ or not module.module_id or not type_.type_name:
            continue
        if not module.is_active or not type_.is_active:
            continue
        m = grouped.setdefault(str(module.module_id), {'module_name': module.module_name, 'types': {}})
        t = m['types'].setdefault(type_.type_name, {'type_icon': type_.type_icon, 'features': []})
        t['features'].append({
            'feature_page_link': to_replica(feature.feature_page_link),
            'feature_icon': feature.feature_icon,
            'feature_name': feature.feature_name,
        })
    return grouped


def save_replica_navbar_json_for_user(user):
    grouped = build_replica_grouped_data(user)
    path = replica_nav_path(user)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(grouped, f, ensure_ascii=False, indent=4)
    return grouped


def load_replica_grouped_data(user):
    path = replica_nav_path(user)
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return save_replica_navbar_json_for_user(user)
