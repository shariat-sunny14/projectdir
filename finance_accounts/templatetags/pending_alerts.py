from django import template

register = template.Library()


@register.filter
def pa_get(d, k):
    """{{ pa.nav|pa_get:feature.feature_page_link }} -> pending count of that menu link (0 when none)."""
    try:
        return int((d or {}).get(k) or 0)
    except Exception:
        return 0


@register.filter
def pa_sum(features, nav):
    """{{ type_data.features|pa_sum:pa.nav }} -> pending count of a whole menu group."""
    try:
        return sum(int((nav or {}).get(f.get('feature_page_link')) or 0) for f in (features or []))
    except Exception:
        return 0


@register.filter
def pa99(n):
    try:
        n = int(n or 0)
    except Exception:
        return n
    return '99+' if n > 99 else str(n)
