"""
Organization-wise system shutdown helpers.

Ekta organization shut down korle sudhu oi org er user ra logout/block hobe,
onno org er kono problem hobe na. Superuser (software admin) kokhono block hoy na.

Record rakha hoy SystemShutdown table e, org_id diye (protiti org er nijer row).
Purono global row (org_id = NULL) sudhu sys_validity (license) er jonno thake.
"""
from datetime import datetime, timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import SystemShutdown

# (minutes, label) - modal er radio option gulo ekhan theke ashe
DURATION_CHOICES = [
    (30, '30 Minutes'),
    (60, '1 Hour'),
    (120, '2 Hours'),
    (360, '6 Hours'),
    (720, '12 Hours'),
    (1440, '24 Hours'),
]
DEFAULT_MINUTES = 360
ALLOWED_MINUTES = {m for m, _ in DURATION_CHOICES}

_CACHE_KEY = 'sys_shutdown_until:{}'
_CACHE_SECONDS = 20


def clean_minutes(value):
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return DEFAULT_MINUTES
    return minutes if minutes in ALLOWED_MINUTES else DEFAULT_MINUTES


def duration_label(minutes):
    return dict(DURATION_CHOICES).get(minutes, f'{minutes} Minutes')


def get_active_shutdown(org_id):
    """Oi org er cholti (meyad shesh hoyni) shutdown record, na thakle None."""
    if not org_id:
        return None
    return (SystemShutdown.objects
            .filter(org_id_id=org_id, is_sys_shut_down=True,
                    sys_down_time_validity__gt=timezone.now())
            .order_by('-sys_id')
            .first())


def shutdown_until(org_id):
    """Cached version (middleware er jonno, protiti request e DB hit na korte)."""
    if not org_id:
        return None
    key = _CACHE_KEY.format(org_id)
    value = cache.get(key)
    if value is None:
        record = get_active_shutdown(org_id)
        value = record.sys_down_time_validity.isoformat() if record else ''
        cache.set(key, value, _CACHE_SECONDS)
    if not value:
        return None
    until = datetime.fromisoformat(value)
    return until if until > timezone.now() else None


def clear_shutdown_cache(org_id):
    cache.delete(_CACHE_KEY.format(org_id))


def start_shutdown(organization, minutes, user):
    """Org er shutdown record create/update kore, shesh howar somoy return kore."""
    until = timezone.now() + timedelta(minutes=minutes)
    record = SystemShutdown.objects.filter(org_id=organization).order_by('-sys_id').first()
    if record:
        record.sys_down_time_validity = until
        record.is_sys_shut_down = True
        record.ss_modifier = user
        record.save()
    else:
        SystemShutdown.objects.create(
            org_id=organization,
            sys_down_time_validity=until,
            is_sys_shut_down=True,
            ss_creator=user,
        )
    clear_shutdown_cache(organization.org_id)
    return until


def lift_shutdown(organization, user):
    SystemShutdown.objects.filter(org_id=organization, is_sys_shut_down=True).update(
        is_sys_shut_down=False, ss_modifier=user, ss_modified_on=timezone.now())
    clear_shutdown_cache(organization.org_id)


def fmt_local(dt):
    return timezone.localtime(dt).strftime('%d %b %Y, %I:%M %p')
