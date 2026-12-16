from .config import REPLICA_ALWAYS_ALLOWED

SESSION_KEY = 'replica_mode'


def _norm(link):
    link = (link or '').strip()
    if not link:
        return ''
    if not link.startswith('/'):
        link = '/' + link
    if not link.endswith('/'):
        link = link + '/'
    return link


ALWAYS = {_norm(l) for l in REPLICA_ALWAYS_ALLOWED}


def is_replica(request):
    session = getattr(request, 'session', None)
    return bool(session is not None and session.get(SESSION_KEY))


def replica_flag_features():
    """Je feature gulo e "Replica?" tick ache."""
    from module_setup.models import feature_list
    return feature_list.objects.filter(is_active=True, feature_id2replica_flag__isnull=False)


def replica_features(user):
    """User ke Replica Access tab theke deya active feature gulo."""
    return replica_flag_features().filter(
        feature_id2replica_access__user_id=user,
        feature_id2replica_access__is_active=True,
    ).select_related('module_id', 'type_id').distinct()


def allowed_links_for(request):
    """Replica mode e ei user kon page link khulte parbe (request e cache)."""
    cached = getattr(request, '_replica_allowed_links', None)
    if cached is None:
        links = replica_features(request.user).values_list('feature_page_link', flat=True)
        cached = {_norm(l) for l in links if l} | ALWAYS
        request._replica_allowed_links = cached
    return cached


def user_has_page(user, link):
    """Main system e user er oi page er access ache kina (main er access_list theke shudhu pora)."""
    if user.is_superuser:
        return True
    from user_setup.models import access_list
    return access_list.objects.filter(user_id=user, is_active=True,
                                      feature_id__feature_page_link=link).exists()
