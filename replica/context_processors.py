def replica_nav(request):
    """Replica login hole:
      * menu (grouped_data) Replica Access theke
      * bell notification shudhu Replica Access er section, count o shei onujayi
    settings e main context processor er pore thake, tai main er value ke override kore."""
    from .access import is_replica
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated or not is_replica(request):
        return {}
    from .nav import load_replica_grouped_data
    context = {'grouped_data': load_replica_grouped_data(user)}

    try:
        import json
        import os
        from django.conf import settings
        from .notifications import replica_notification_context
        path = os.path.join(settings.BASE_DIR, 'notification_data', 'notification_data.json')
        data = {}
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        context.update(replica_notification_context(user, data))
    except Exception:
        pass
    return context
