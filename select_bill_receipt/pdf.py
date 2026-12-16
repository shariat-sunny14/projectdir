"""
Save PDF for the bill receipt / delivery chalan window.

The browser sends the SAME print document it prints (bill_receipt/js/
tbox_receipt.js -> docHtml).  A real Chromium print engine turns it into
the PDF: vector text, the chosen paper, @page margins, letterhead, footer,
signature and "Page X of Y" - exactly like Print, never a picture.

Engines, first one that works is used (nothing to configure):
  1. Playwright, if it is installed  (pip install playwright;
     python -m playwright install chromium) - optional.
  2. Microsoft Edge / Google Chrome already on this computer, run headless
     (Windows 10/11 always has Edge).  No pip install needed.
     Another browser:  RECEIPT_PDF_BROWSER = r'C:\\path\\to\\chrome.exe'
     in settings.py (or the same name as an environment variable).

How: the document is kept for a moment in the temp folder under a one-time
random token and the engine opens it from this site
(/receipt_pdf/doc/<token>/), so css, fonts, logo and barcode load the same
way they do for Print.  That page runs no scripts and loads nothing from
outside this site (Content-Security-Policy) and is deleted right after.

Only when no engine works the view answers 501 and the window makes the
PDF in the browser (html2canvas + jsPDF) as before.
Note for gunicorn: the engine loads css from this same server while the
request waits, so run it with 2+ workers or threads (runserver is fine).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

MAX_HTML = 6 * 1024 * 1024
DOC_DIR = Path(tempfile.gettempdir()) / 'tbox_receipt_pdf'
DOC_TTL = 300                      # seconds a document may wait in the temp folder
TOKEN_RE = re.compile(r'^[0-9a-f]{32}$')
CSP = ("default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; script-src 'none'; connect-src 'none'; frame-src 'none'; "
       "object-src 'none'; form-action 'none'; base-uri 'self'")
# the datepicker middleware skips a page that already has this text
NO_DATEPICKER = '<!-- tbox_datepicker/tbox_datepicker: not used in the PDF -->'


def _safe_name(name):
    name = re.sub(r'[\\/:*?"<>|\r\n]+', ' ', name or '').strip() or 'Receipt'
    return name[:120]


def _clean_old():
    try:
        now = time.time()
        for f in DOC_DIR.glob('*.html'):
            try:
                if now - f.stat().st_mtime > DOC_TTL:
                    f.unlink()
            except OSError:
                pass
    except OSError:
        pass


# ---------------------------------------------------------------- engines
def _pdf_playwright(url):
    from playwright.sync_api import sync_playwright   # ImportError: not installed

    with sync_playwright() as p:
        last = None
        for kw in ({}, {'channel': 'msedge'}, {'channel': 'chrome'}):
            try:
                browser = p.chromium.launch(**kw)
            except Exception as e:   # this browser is not installed
                last = e
                continue
            try:
                page = browser.new_page()
                page.goto(url, wait_until='networkidle', timeout=30000)
                try:
                    page.evaluate('document.fonts ? document.fonts.ready.then(() => true) : true')
                except Exception:
                    pass
                page.emulate_media(media='print')
                return page.pdf(prefer_css_page_size=True, print_background=True)
            finally:
                browser.close()
        raise RuntimeError('playwright: no browser (%s)' % last)


def _browser_path():
    custom = getattr(settings, 'RECEIPT_PDF_BROWSER', '') or os.environ.get('RECEIPT_PDF_BROWSER', '')
    found = [custom] if custom else []
    if os.name == 'nt':
        for env in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'PROGRAMW6432', 'LOCALAPPDATA'):
            base = os.environ.get(env)
            if base:
                found += [os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
                          os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'),
                          os.path.join(base, 'BraveSoftware', 'Brave-Browser', 'Application', 'brave.exe')]
    elif sys.platform == 'darwin':
        found += ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
                  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
                  '/Applications/Chromium.app/Contents/MacOS/Chromium']
    for name in ('msedge', 'chrome', 'google-chrome', 'google-chrome-stable', 'chromium',
                 'chromium-browser', 'microsoft-edge', 'microsoft-edge-stable', 'brave-browser'):
        p = shutil.which(name)
        if p:
            found.append(p)
    for f in found:
        if f and os.path.isfile(f):
            return f
    return None


def _pdf_browser(url):
    exe = _browser_path()
    if not exe:
        raise RuntimeError('no Edge / Chrome found')
    work = tempfile.mkdtemp(prefix='tbox_pdf_')
    out = os.path.join(work, 'receipt.pdf')
    args = [exe, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
            '--disable-extensions', '--disable-sync', '--disable-background-networking',
            '--disable-component-update', '--disable-features=Translate,MediaRouter',
            '--hide-scrollbars', '--mute-audio',
            '--user-data-dir=' + os.path.join(work, 'profile'),   # own profile: works while Edge is open
            '--no-pdf-header-footer', '--print-to-pdf-no-header',
            '--run-all-compositor-stages-before-draw', '--virtual-time-budget=10000',
            '--print-to-pdf=' + out, url]
    if os.name != 'nt' and hasattr(os, 'geteuid') and os.geteuid() == 0:
        args.insert(1, '--no-sandbox')
    flags = 0x08000000 if os.name == 'nt' else 0      # CREATE_NO_WINDOW
    try:
        subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=90, creationflags=flags)
        with open(out, 'rb') as f:
            data = f.read()
        if not data.startswith(b'%PDF'):
            raise RuntimeError('browser wrote no PDF')
        return data
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- views
@login_required
@require_POST
def receiptPdfAPI(request):
    html = request.POST.get('html') or ''
    if not html or len(html) > MAX_HTML:
        return JsonResponse({'success': False, 'errmsg': 'Nothing to print'}, status=400)

    # css / fonts / logo links point at the address the browser used; the engine opens
    # this server's own address, so everything stays on one site
    base = request.build_absolute_uri('/')
    m = re.search(r'<base href="([^"]+)"', html[:4096])
    if m and m.group(1) != base:
        html = html.replace(m.group(1), base)

    _clean_old()
    token = uuid.uuid4().hex
    try:
        DOC_DIR.mkdir(parents=True, exist_ok=True)
        doc = DOC_DIR / (token + '.html')
        doc.write_text(html + NO_DATEPICKER, encoding='utf-8')
    except OSError as e:
        return JsonResponse({'success': False, 'errmsg': 'pdf_failed: %s' % e}, status=501)
    url = request.build_absolute_uri(reverse('receipt_pdf_doc', args=[token]))

    pdf, errors = None, []
    try:
        for engine in (_pdf_playwright, _pdf_browser):
            try:
                pdf = engine(url)
                break
            except ImportError:
                errors.append('playwright not installed')
            except Exception as e:   # not installed, timeout ...
                errors.append('%s: %s' % (engine.__name__, e))
    finally:
        try:
            doc.unlink()
        except OSError:
            pass

    if not pdf:
        return JsonResponse({'success': False, 'errmsg': 'pdf_failed', 'detail': errors}, status=501)
    resp = HttpResponse(pdf, content_type='application/pdf')
    resp['Content-Disposition'] = 'attachment; filename="%s.pdf"' % _safe_name(request.POST.get('name'))
    return resp


@require_GET
def receiptPdfDocAPI(request, token):
    """the print document for the PDF engine (one-time token, no login: the engine has no session)"""
    if not TOKEN_RE.match(token or ''):
        raise Http404()
    doc = DOC_DIR / (token + '.html')
    try:
        if time.time() - doc.stat().st_mtime > DOC_TTL:
            raise Http404()
        html = doc.read_text(encoding='utf-8')
    except OSError:
        raise Http404()
    resp = HttpResponse(html, content_type='text/html; charset=utf-8')
    resp['Content-Security-Policy'] = CSP
    resp['Content-Disposition'] = 'inline'        # page add-ons (cash point bar) skip it
    resp['Cache-Control'] = 'no-store'
    resp['X-Robots-Tag'] = 'noindex'
    resp['Referrer-Policy'] = 'no-referrer'
    return resp
