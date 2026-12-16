"""Replica login e bell notification: shudhu Replica Access e thaka section."""
from .access import replica_features
from .config import NOTIFICATION_SECTIONS


def _raw_links(user):
    return {(l or '').strip() for l in replica_features(user).values_list('feature_page_link', flat=True)}


def _variants(link):
    link = (link or '').strip()
    return {link, '/' + link.strip('/') + '/'} if link.startswith('/') else {link}


def allowed_sections(user):
    links = _raw_links(user)
    return {key for key, (_tbl, link) in NOTIFICATION_SECTIONS.items() if _variants(link) & links}


def hidden_tables(user):
    allowed = allowed_sections(user)
    return [tbl for key, (tbl, _l) in NOTIFICATION_SECTIONS.items() if key not in allowed]


def _count(key, item):
    if not isinstance(item, dict):
        return 0
    for name in ('pen_del_chalan_count', 'unapproved_count', 'pending_count'):
        if name in item:
            try:
                return int(item[name] or 0)
            except (TypeError, ValueError):
                return 0
    return 0


def replica_notification_context(user, data):
    """Main er notification data (same json) theke replica er jonno: na-thaka section khali,
    ar total_data_count notun kore gona."""
    allowed = allowed_sections(user)
    out = {}
    for key in NOTIFICATION_SECTIONS:
        out[key] = data.get(key, {}) if key in allowed else {}

    totals = {}
    for ob_key in (data.get('total_data_count') or {}).keys():
        org = str(ob_key).split('_', 1)[0]
        total = 0
        for key in allowed:
            section = out.get(key) or {}
            if key == 'grouped_invoice':
                total += _count(key, section.get(ob_key))
            else:
                total += _count(key, section.get(org))
        totals[ob_key] = total
    out['total_data_count'] = totals
    return out
