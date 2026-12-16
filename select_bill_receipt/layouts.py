"""
Receipt / delivery-chalan print templates ("layouts").

A layout only decides the PAGE around the bill: paper size, margins,
blank space for a pre-printed pad, where the letterhead / footer go,
the barcode position and the print size.  The bill BODY (customer box,
item table, totals, payments, balance, signature) is never touched.

Keys stored in in_bill_receipts.receipt_layout / chalan_layout:
    "preset:<name>"   one of PRESETS below
    "custom:<id>"     a row of in_receipt_layouts
"""
import json
import re

PAPERS = {
    'A4': {'label': 'A4 — 210 × 297 mm', 'w': 210, 'h': 297},
    'A5': {'label': 'A5 — 148 × 210 mm', 'w': 148, 'h': 210},
    'Letter': {'label': 'US Letter — 216 × 279 mm', 'w': 216, 'h': 279},
    'Legal': {'label': 'Legal — 216 × 356 mm', 'w': 216, 'h': 356},
}

ORDERS = {
    'lh_body_ft': 'Letterhead · Bill · Footer',
    'body_lh_ft': 'Bill · Letterhead · Footer',
    'lh_ft_body': 'Letterhead · Footer · Bill',
}

PADS = {
    'none': 'None — plain paper',
    'top': 'On top only',
    'bottom': 'At the bottom only',
    'both': 'On top and at the bottom',
}

CODES = {
    'body': 'In the bill (beside the copy name)',
    'header': 'Beside the letterhead',
    'bottom_right': 'Bottom right',
    'bottom_left': 'Bottom left',
    'none': 'No barcode',
}

# letterhead (header) designs: key -> (name, short description).  Same company
# data in every one (logo, name, note, address, phones, email, website, fax and
# the BILL RECEIPT / INVOICE badge); only the look changes.  The CSS for each is
# .tbr-lh--<key> in static/bill_receipt/css/tbox_receipt.css (first 3) and
# static/bill_receipt/css/tbr_headers.css (the rest).  Gallery order.
HEADER_DESIGNS = {
    'tbox': ('Classic TBOX', 'Logo left, details in the middle, the bill badge on the right, colour strip on top.'),
    'center': ('Centered', 'Logo, name and details in the middle; the bill title between two fine lines.'),
    'compact': ('Compact', 'A small, low header: more room for the bill.'),
    'banner': ('Executive band', 'Name and details on a colour panel with a slanted edge; the title on the light side.'),
    'right': ('Logo right', 'Mirror layout: the bill title on the left with a colour bar, company on the right.'),
    'minimal': ('Swiss minimal', 'Clean letters, no boxes: contacts in one line, a small colour mark over the title.'),
    'boxed': ('Soft card', 'The header on a soft tinted card with rounded corners.'),
    'sidebar': ('Accent column', 'The logo sits on a slanted colour column on the left.'),
    'elegant': ('Classic serif', 'Centered serif name in capitals, the bill title between small diamonds.'),
    'ribbon': ('Ribbon tag', 'The bill title as a ribbon tag at the top right.'),
    'bold': ('Statement', 'A big, strong company name with a short colour bar; solid title block.'),
    'round': ('Soft round', 'Round logo with a colour ring and a pill shaped title.'),
    'twotone': ('Two-tone', 'Name on a colour band, address and contacts on a light band under it.'),
    'corporate': ('Corporate', 'Name and address on the left, phone / email / web in a column on the right.'),
    'title_left': ('Invoice style', 'BILL RECEIPT in big letters on the left, the company on the right.'),
}
HEADER_STYLES = {k: v[0] for k, v in HEADER_DESIGNS.items()}

DEFAULTS = {
    'paper': 'A4',
    'order': 'lh_body_ft',
    'letterhead': True,
    'header_style': 'tbox',
    'header_note': '',
    'footer': True,
    'footer_text': '',
    'mt': 8, 'mr': 8, 'mb': 12, 'ml': 8,
    'pad': 'none',
    'pad_top': 0,
    'pad_bottom': 0,
    'code': 'body',
    'scale': 100,
    'accent': '#1f2937',
}


def _p(name, desc, **cfg):
    c = dict(DEFAULTS)
    c.update(cfg)
    return {'name': name, 'desc': desc, 'config': c}


# order matters: this is the gallery order
PRESETS = {
    'classic': _p('Classic', 'Your letterhead on top, the bill in the middle, your footer at the bottom.'),
    'bill_first': _p('Bill first', 'The bill on top; the letterhead and your footer together at the bottom.',
                     order='body_lh_ft', code='bottom_left'),
    'footer_under_letterhead': _p('Footer under letterhead', 'Your letterhead, then the footer details (contact, note), then the bill.',
                                  order='lh_ft_body'),
    'preprinted_pad': _p('Pre-printed pad', 'For pads with their own printed header and footer: blank space kept for both; only the bill prints.',
                         letterhead=False, footer=False, pad='both', pad_top=33, pad_bottom=15),
    'preprinted_letterhead': _p('Pre-printed letterhead', 'For pads with a printed header only: blank space on top, then the bill. Same page as the old "Pad Receipt".',
                                letterhead=False, footer=False, pad='top', pad_top=33),
    'preprinted_footer': _p('Pre-printed footer', 'For pads with a printed footer only: your letterhead and the bill, blank space at the bottom.',
                            footer=False, pad='bottom', pad_bottom=20),
    'a5_pad': _p('Pre-printed pad (A5)', 'A small A5 pad with its own printed header and footer: blank space kept for both.',
                 paper='A5', letterhead=False, footer=False, pad='both', pad_top=25, pad_bottom=12,
                 mt=5, mr=5, mb=10, ml=5, scale=72),
    'compact_a5': _p('Compact (A5)', 'Half an A4 sheet: compact letterhead, the bill and your footer with narrow margins.',
                     paper='A5', header_style='compact', mt=5, mr=5, mb=10, ml=5, scale=72),
    'us_letter': _p('US Letter', 'Letter paper (216 × 279 mm): the letterhead, the bill and your footer.', paper='Letter'),
    'legal': _p('Long sheet (Legal)', 'A Legal sheet (216 × 356 mm): room for a long bill on one page.', paper='Legal'),
    'large_print': _p('Large print', 'Bigger letters, easier to read; a long bill may need a second page.', scale=112, mr=6, ml=6),
    'fit_more': _p('Fit more (small print)', 'Smaller letters and narrow margins: a long bill fits on one A4 page.',
                   scale=86, mt=6, mr=6, mb=10, ml=6, header_style='compact'),
    'file_margin': _p('File margin', 'A wide left margin (25 mm) for punching holes or binding into a file.', ml=25),
    'without_barcode': _p('Without barcode', 'The classic page with no barcode.', code='none'),
}

# old receipt_name / chalan_name -> preset used when no template was chosen yet
LEGACY = {
    'board_receipt': 'preprinted_letterhead',
    'board_chalan': 'preprinted_letterhead',
    'board_receipt_with_header': 'classic',
    'board_chalan_with_header': 'classic',
}

HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


def _num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    v = max(lo, min(hi, v))
    return int(v) if float(v).is_integer() else round(v, 1)


def _bool(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ('1', 'true', 'on', 'yes')


def normalize(cfg):
    """Clean a config coming from the browser / database."""
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg or '{}')
        except ValueError:
            cfg = {}
    cfg = cfg if isinstance(cfg, dict) else {}
    out = dict(DEFAULTS)
    out['paper'] = cfg.get('paper') if cfg.get('paper') in PAPERS else DEFAULTS['paper']
    out['order'] = cfg.get('order') if cfg.get('order') in ORDERS else DEFAULTS['order']
    out['pad'] = cfg.get('pad') if cfg.get('pad') in PADS else DEFAULTS['pad']
    out['code'] = cfg.get('code') if cfg.get('code') in CODES else DEFAULTS['code']
    out['header_style'] = cfg.get('header_style') if cfg.get('header_style') in HEADER_STYLES else DEFAULTS['header_style']
    out['letterhead'] = _bool(cfg.get('letterhead', DEFAULTS['letterhead']))
    out['footer'] = _bool(cfg.get('footer', DEFAULTS['footer']))
    out['header_note'] = str(cfg.get('header_note') or '')[:150]
    out['footer_text'] = str(cfg.get('footer_text') or '')[:250]
    for k in ('mt', 'mr', 'mb', 'ml'):
        out[k] = _num(cfg.get(k), 0, 40, DEFAULTS[k])
    out['pad_top'] = _num(cfg.get('pad_top'), 0, 120, 0)
    out['pad_bottom'] = _num(cfg.get('pad_bottom'), 0, 120, 0)
    if out['pad'] in ('none', 'bottom'):
        out['pad_top'] = 0
    if out['pad'] in ('none', 'top'):
        out['pad_bottom'] = 0
    out['scale'] = _num(cfg.get('scale'), 50, 140, 100)
    acc = str(cfg.get('accent') or '')
    out['accent'] = acc if HEX.match(acc) else DEFAULTS['accent']
    return out


def preset_list():
    return [{'key': 'preset:' + k, 'id': k, 'name': v['name'], 'desc': v['desc'], 'config': v['config']}
            for k, v in PRESETS.items()]


def options():
    """Select options for the editor (sent to the page as JSON)."""
    return {
        'papers': [{'v': k, 't': v['label'], 'w': v['w'], 'h': v['h']} for k, v in PAPERS.items()],
        'orders': [{'v': k, 't': v} for k, v in ORDERS.items()],
        'pads': [{'v': k, 't': v} for k, v in PADS.items()],
        'codes': [{'v': k, 't': v} for k, v in CODES.items()],
        'header_styles': [{'v': k, 't': v} for k, v in HEADER_STYLES.items()],
        'defaults': DEFAULTS,
    }


# bill body design: Old = the boxed bill / chalan as before, New = clean invoice look,
# and 10 more looks of the same New layout data (same fields; each company can pick its own).
# key (max 10 letters: in_bill_receipts.receipt_style / chalan_style, in_receipt_print_prefs.style)
#   -> short name ("<name> Receipt" / "<name> Chalan"), description
# The look itself: bill_receipt/css/tbr_styles.css (.tbr-st-<key>), list also in tbox_receipt.js + receipt_manager.js
DESIGNS = {
    'old': ('Old', 'The boxed bill as before: customer box, item grid, totals table.'),
    'new': ('New', 'Clean invoice: details in columns, ruled item list, totals and PAID / DUE stamp.'),
    'minimal': ('Minimal', 'Only black hairlines and white space: no boxes, no colour bands.'),
    'boxed': ('Boxed Grid', 'Every part in a full black grid: details, items, payments and totals.'),
    'band': ('Bold Band', 'A solid colour band with the copy name on top, coloured item header.'),
    'thermal': ('Thermal', 'Narrow slip look in typewriter letters, centred on the page.'),
    'card': ('Modern Card', 'Details, items and totals in rounded black-framed cards.'),
    'ledger': ('Ledger', 'Classic account book: serif letters, column rules, double lines.'),
    'twocol': ('Two Column', 'Customer details in a side panel on the left, items and totals on the right.'),
    'stripe': ('Zebra Stripe', 'Dark item header and grey striped rows, easy to follow line by line.'),
    'elegant': ('Elegant', 'Centred title, thick top / bottom rules (book-table look), no row lines.'),
    'corporate': ('Corporate', 'Colour side bar, titled sections and a framed totals box.'),
}
STYLES = {k: v[0] + ' Receipt' for k, v in DESIGNS.items()}
CHALAN_STYLES = {k: v[0] + ' Chalan' for k, v in DESIGNS.items()}


def style_list(doc='receipt'):
    """[{v, t, desc}] for the print window / Print Settings"""
    names = CHALAN_STYLES if doc == 'chalan' else STYLES
    return [{'v': k, 't': names[k], 'desc': v[1]} for k, v in DESIGNS.items()]


def style_label(style, doc='receipt'):
    return (CHALAN_STYLES if doc == 'chalan' else STYLES).get(style, '')


def receipt_style(org_id, doc='receipt'):
    """'old', 'new' or one of the other DESIGNS keys for this org's bill receipt (doc='receipt') or delivery chalan (doc='chalan')"""
    if doc not in ('receipt', 'chalan') or not org_id:
        return 'old'
    field = 'chalan_style' if doc == 'chalan' else 'receipt_style'
    try:
        from .models import in_bill_receipts
        v = in_bill_receipts.objects.filter(org_id=org_id).values_list(field, flat=True).first()
    except Exception:          # migration not run yet
        return 'old'
    return v if v in STYLES else 'old'


def resolve(org_id, doc='receipt', override=None, legacy_name=None):
    """
    Config dict the receipt / chalan page prints with.
    doc: 'receipt' or 'chalan'.  override: a key ("preset:x" / "custom:1")
    used by the manager's "Preview" button before saving.
    """
    from .models import in_bill_receipts, in_receipt_layouts

    key = override or ''
    rec = None
    if not key and org_id:
        rec = in_bill_receipts.objects.filter(org_id=org_id).first()
        if rec:
            key = (rec.receipt_layout if doc == 'receipt' else rec.chalan_layout) or ''
            if not legacy_name:
                legacy_name = rec.receipt_name if doc == 'receipt' else rec.chalan_name

    name, cfg = None, None
    header_preview = False
    if key.lstrip().startswith('{'):
        # unsaved settings from the manager's "Preview with last bill"
        try:
            header_preview = bool(json.loads(key).get('header_preview'))
        except (ValueError, AttributeError):
            header_preview = False
        name, cfg = 'Preview', normalize(key)
        key = 'preview'
    elif key.startswith('custom:'):
        try:
            lay = in_receipt_layouts.objects.filter(layout_id=int(key.split(':', 1)[1]), is_active=True).first()
        except (TypeError, ValueError):
            lay = None
        if lay:
            name, cfg = lay.layout_name, normalize(lay.config)
    elif key.startswith('preset:') and key[7:] in PRESETS:
        p = PRESETS[key[7:]]
        name, cfg = p['name'], dict(p['config'])

    if cfg is None:
        pk = LEGACY.get(legacy_name or '', 'classic')
        key = 'preset:' + pk
        name, cfg = PRESETS[pk]['name'], dict(PRESETS[pk]['config'])

    # the company's own header design wins over the template's letterhead style
    # (not for a header preview from the manager: that one asks for its own)
    hd, hc = header_design(org_id), header_color(org_id)
    cfg['header_design'] = hd
    cfg['header_color'] = hc
    if not header_preview:
        if hd:
            cfg['header_style'] = hd
        if hc:
            cfg['accent'] = hc

    cfg['paper_w'] = PAPERS[cfg['paper']]['w']
    cfg['paper_h'] = PAPERS[cfg['paper']]['h']
    cfg['key'] = key
    cfg['name'] = name
    cfg['doc'] = doc
    cfg['style'] = receipt_style(org_id, doc)
    return cfg


def choices(org_id):
    """ready-made + own templates, for the template switch on the bill / chalan window"""
    from .models import in_receipt_layouts
    out = [{'key': 'preset:' + k, 'name': v['name'], 'config': v['config'], 'own': False}
           for k, v in PRESETS.items()]
    if org_id:
        for lay in in_receipt_layouts.objects.filter(org_id=org_id, is_active=True).order_by('layout_id'):
            out.append({'key': f'custom:{lay.layout_id}', 'name': lay.layout_name,
                        'config': normalize(lay.config), 'own': True})
    hd, hc = header_design(org_id), header_color(org_id)
    for c in out:
        c['config'] = dict(c['config'], paper_w=PAPERS[c['config']['paper']]['w'],
                           paper_h=PAPERS[c['config']['paper']]['h'])
        if hd:
            # the company's header design: same on every template in the print window
            c['config']['header_style'] = hd
        if hc:
            c['config']['accent'] = hc
    return out


def header_list():
    """header designs for the manager gallery / print window"""
    return [{'v': k, 't': v[0], 'desc': v[1]} for k, v in HEADER_DESIGNS.items()]


def color_list():
    return [{'v': k, 't': t} for k, t in HEADER_COLORS]


# ready colours for the header (any other colour can be picked too)
HEADER_COLORS = [
    ('#1f2937', 'Charcoal'), ('#0f172a', 'Midnight'), ('#1e3a8a', 'Navy'), ('#1d4ed8', 'Royal blue'),
    ('#0e7490', 'Ocean'), ('#0f766e', 'Teal'), ('#047857', 'Emerald'), ('#3f6212', 'Olive'),
    ('#9f1239', 'Maroon'), ('#b91c1c', 'Crimson'), ('#be185d', 'Rose'), ('#6b21a8', 'Plum'),
    ('#92400e', 'Brown'), ('#b45309', 'Amber'), ('#a16207', 'Gold'),
]


def header_color(org_id):
    """the company's header colour '#rrggbb', '' = the template's colour"""
    if not org_id:
        return ''
    try:
        from .models import in_bill_receipts
        v = in_bill_receipts.objects.filter(org_id=org_id).values_list('header_color', flat=True).first()
    except Exception:          # migration not run yet
        return ''
    return v if v and HEX.match(v) else ''


def header_design(org_id):
    """the company's chosen header design key, '' = as the template says"""
    if not org_id:
        return ''
    try:
        from .models import in_bill_receipts
        v = in_bill_receipts.objects.filter(org_id=org_id).values_list('header_design', flat=True).first()
    except Exception:          # migration not run yet
        return ''
    return v if v in HEADER_DESIGNS else ''


# ---------------- each user's own print window settings ----------------
# fonts the user can pick for the bill (window, Print and Save PDF).  Only
# fonts that come with Windows, each with fallbacks, so the PDF engine on any
# server still prints a close match.  '' = the font the bill always had.
FONTS = {
    'default': ('Default', ''),
    'segoe': ('Segoe UI', '"Segoe UI", Arial, sans-serif'),
    'arial': ('Arial', 'Arial, Helvetica, "Liberation Sans", sans-serif'),
    'calibri': ('Calibri', 'Calibri, Carlito, Arial, sans-serif'),
    'tahoma': ('Tahoma', 'Tahoma, Verdana, "DejaVu Sans", sans-serif'),
    'verdana': ('Verdana', 'Verdana, Geneva, "DejaVu Sans", sans-serif'),
    'trebuchet': ('Trebuchet MS', '"Trebuchet MS", Arial, sans-serif'),
    'times': ('Times New Roman', '"Times New Roman", Times, "Liberation Serif", serif'),
    'georgia': ('Georgia', 'Georgia, "Times New Roman", serif'),
    'cambria': ('Cambria', 'Cambria, Caladea, Georgia, serif'),
    'courier': ('Courier New', '"Courier New", Courier, "Liberation Mono", monospace'),
}
FONT_SIZES = list(range(80, 135, 5))      # % of the normal size, 100 = default
FONT_SIZE_DEFAULT = 100
SIGN_MIN, SIGN_MAX = -15, 150             # mm: + moves the signature up, - down


def font_options():
    return [{'v': k, 't': v[0], 'css': v[1]} for k, v in FONTS.items()]


def clean_pref(field, value):
    """a value the user sent for one print window setting -> what is saved (None = default)"""
    v = '' if value is None else str(value).strip()
    if field == 'style':
        return v if v in STYLES else None
    if field == 'font_family':
        return v if v in FONTS and v != 'default' else None
    if field == 'font_size':
        try:
            n = int(float(v))
        except ValueError:
            return None
        n = max(FONT_SIZES[0], min(FONT_SIZES[-1], n))
        return None if n == FONT_SIZE_DEFAULT else n
    if field == 'sign_offset':
        try:
            n = int(round(float(v)))
        except ValueError:
            return None
        n = max(SIGN_MIN, min(SIGN_MAX, n))
        return n or None
    if field == 'header':
        return v if v in HEADER_DESIGNS else None
    if field == 'header_color':
        return v.lower() if HEX.match(v) else None
    if field == 'layout':
        if v.startswith('preset:') and v[7:] in PRESETS:
            return v
        if re.match(r'^custom:\d+$', v):
            return v
        return None
    return None


def pref_dict(pref):
    """one in_receipt_print_prefs row (or None) -> what the print window uses"""
    return {
        'footer': pref.footer if pref else None,
        'layout': (pref.layout or '') if pref else '',
        'style': (pref.style or '') if pref else '',
        'font_size': (pref.font_size or FONT_SIZE_DEFAULT) if pref else FONT_SIZE_DEFAULT,
        'font_family': (pref.font_family or 'default') if pref else 'default',
        'sign_offset': (pref.sign_offset or 0) if pref else 0,
        'header': (getattr(pref, 'header', None) or '') if pref else '',
        'header_color': (getattr(pref, 'header_color', None) or '') if pref else '',
    }


def user_prefs(user):
    """{'receipt': {...}, 'chalan': {...}} for the print window of this user"""
    out = {'receipt': pref_dict(None), 'chalan': pref_dict(None)}
    if not user or not getattr(user, 'is_authenticated', False):
        return out
    try:
        from .models import in_receipt_print_prefs
        for p in in_receipt_print_prefs.objects.filter(user=user, doc__in=('receipt', 'chalan')):
            out[p.doc] = pref_dict(p)
    except Exception:          # migration not run yet
        pass
    return out


def print_context(org_id, doc='receipt', override=None, legacy_name=None):
    """extra context for the pad receipt / chalan templates (print page only, no bill data)"""
    try:
        cfg, opts = resolve(org_id, doc, override, legacy_name), choices(org_id)
    except Exception:
        # never block a bill from opening because of a print setting
        cfg = dict(PRESETS['classic']['config'], paper_w=210, paper_h=297,
                   key='preset:classic', name='Classic', doc=doc)
        opts = []
    # a template given in the address (Print Settings "Preview") wins over the user's own pick
    cfg['override'] = bool(override)
    return {
        'tbr_layout': cfg,
        'tbr_layout_json': _script_json(cfg),
        'tbr_choices_json': _script_json(opts),
    }


def _script_json(value):
    """JSON that is safe inside <script type="application/json">"""
    from django.utils.safestring import mark_safe
    s = json.dumps(value).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return mark_safe(s)
