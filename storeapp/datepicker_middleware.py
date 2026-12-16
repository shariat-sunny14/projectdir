"""Premium datepicker on every page.

Adds the TBOX datepicker (static/tbox_datepicker/) to every full HTML page the app renders, just before </body>,
so every <input type="date"> in every template (and every one added later by JS or AJAX) gets it without touching
the templates one by one. AJAX fragments and non-HTML responses are left alone.
Turn it off with  TBOX_DATEPICKER = False  in settings.py, or by removing the line from MIDDLEWARE.
"""
from django.conf import settings
from django.templatetags.static import static

VERSION = '1'
MARKER = b'tbox_datepicker/tbox_datepicker'


def _tags():
    css = static('tbox_datepicker/tbox_datepicker.css')
    js = static('tbox_datepicker/tbox_datepicker.js')
    return ('<link rel="stylesheet" href="%s?v=%s">\n<script src="%s?v=%s" defer></script>\n'
            % (css, VERSION, js, VERSION))


class DatePickerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not getattr(settings, 'TBOX_DATEPICKER', True):
            return response
        try:
            if getattr(response, 'streaming', False) or response.get('Content-Encoding'):
                return response
            if 'text/html' not in response.get('Content-Type', ''):
                return response
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return response
            content = response.content
            if MARKER in content:
                return response
            idx = content.lower().rfind(b'</body>')
            if idx == -1:
                return response
            tag = _tags().encode(response.charset or 'utf-8')
            response.content = content[:idx] + tag + content[idx:]
            if response.has_header('Content-Length'):
                response['Content-Length'] = str(len(response.content))
        except Exception:
            pass
        return response
