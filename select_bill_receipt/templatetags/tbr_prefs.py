"""
{% load tbr_prefs %}{% tbr_user_prefs %}  ->  JSON (safe in <script type="application/json">)
with the signed-in user's own print window settings for the bill receipt and
the delivery chalan, so the window opens straight away with them (no flicker).
"""
from django import template

from .. import layouts

register = template.Library()


@register.simple_tag(takes_context=True)
def tbr_user_prefs(context):
    request = context.get('request')
    user = getattr(request, 'user', None)
    if not user or not getattr(user, 'is_authenticated', False):
        return layouts._script_json(None)
    try:
        data = layouts.user_prefs(user)
    except Exception:
        return layouts._script_json(None)
    data['fonts'] = layouts.font_options()
    data['headers'] = layouts.header_list()
    data['colors'] = layouts.color_list()
    return layouts._script_json(data)
