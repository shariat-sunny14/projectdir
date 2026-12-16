"""
Replica mode e shob URL er age /rep/v2/ thake.

  /rep/v2/item_pos_billing/   ->  replica router  ->  main er /item_pos_billing/ view
  /rep/v2/get_xyz_data/?a=1   ->  replica router  ->  main er /get_xyz_data/ view

Main er code e kono change nai: router shudhu URL ta resolve kore main view ke call kore.
Main login e /rep/v2/ URL kaj kore na (404).
"""
from django.conf import settings

PREFIX = '/rep/v2'

# ei path gulo kokhono /rep/v2/ pabe na
_SKIP = [
    PREFIX + '/',
    '/accounts/rep/v2/',
    '/accounts/login/',
    '/user/logout/',
    '/logout-all/',
    '/admin/',
    '/favicon',
]


def _skip_list():
    extra = [getattr(settings, 'STATIC_URL', '/static/') or '/static/',
             getattr(settings, 'MEDIA_URL', '/media/') or '/media/']
    extra = [('/' + e.lstrip('/')) if not e.startswith('http') else None for e in extra]
    # '/' er moto khub chhoto value hole bad (na hole shob kichu skip hoye jabe)
    return _SKIP + [e for e in extra if e and len(e.strip('/')) > 0] + ['/static/', '/media/']


def is_prefixed(path):
    return path == PREFIX or path.startswith(PREFIX + '/')


def should_route(path):
    """Ei path ki replica mode e /rep/v2/ diye jabe?"""
    if not path or not path.startswith('/') or path.startswith('//'):
        return False
    return not any(path.startswith(s) for s in _skip_list())


def to_replica(path):
    """'/x/?a=1' -> '/rep/v2/x/?a=1' (dorkar hole)."""
    if not path or not path.startswith('/') or path.startswith('//'):
        return path
    only_path = path.split('?', 1)[0].split('#', 1)[0]
    if is_prefixed(only_path) or not should_route(only_path):
        return path
    return PREFIX + path


def strip_prefix(path):
    if is_prefixed(path):
        rest = path[len(PREFIX):]
        return rest or '/'
    return path
