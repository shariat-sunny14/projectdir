"""
Replica login e main er button access (access_list) gulo Replica Access onujayi chole.

Main code e access_list.objects.filter(user_id=..., feature_id__feature_page_link='XYZBTN') diye
button dekhano hoy. Replica request cholar shomoy (state.REPLICA_ACTIVE) ei manager shudhu oi
access row gulo dey, je feature oi user ke Replica Access tab e deya ache.

Main login e REPLICA_ACTIVE kokhono True hoy na, tai main er query hubohu age moto thake.
Main er kono file bodlano hoy na: app chalu hobar shomoy (apps.ready) shudhu access_list er
manager instance er class ta ekta subclass e bodlano hoy.
"""
from django.db.models import Exists, OuterRef

from .state import REPLICA_ACTIVE


def install():
    from user_setup.models import access_list
    manager = access_list._meta.default_manager
    base = manager.__class__
    if getattr(base, '_replica_patched', False):
        return

    class ReplicaAwareAccessManager(base):
        _replica_patched = True

        def get_queryset(self):
            qs = super().get_queryset()
            if REPLICA_ACTIVE.get():
                from .models import replica_access
                qs = qs.filter(Exists(replica_access.objects.filter(
                    user_id=OuterRef('user_id'),
                    feature_id=OuterRef('feature_id'),
                    is_active=True,
                )))
            return qs

    ReplicaAwareAccessManager.__name__ = base.__name__
    ReplicaAwareAccessManager.__qualname__ = base.__qualname__
    for m in access_list._meta.managers:
        if m.__class__ is base:
            m.__class__ = ReplicaAwareAccessManager
