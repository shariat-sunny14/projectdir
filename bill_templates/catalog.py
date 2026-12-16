"""
Print Settings > Select Bill Templates : the ready-made screen templates.

Each organization picks one shop type per screen.  The value stored in
in_apps_templates is exactly what it always was, so the billing page
(item_pos.views.item_posAPI) and the Cancel / Refund / Due Collection page
(refund_due_collection.views.dueRefundManageAPI) work unchanged:

    billing_temp      "pharmacy_store"                -> item_pos/pos_billing/pharmacy_store.html
    inv_can_temp      "pharmacy_store/invoice_cancel" -> cancel_refund_due_collections/pharmacy_store/invoice_cancel.html
    item_can_temp     "pharmacy_store/item_wise_invoice_cancel"
    refund_coll_temp  "pharmacy_store/refund_collection"
    due_coll_temp     "pharmacy_store/due_collections"

An empty billing_temp means the standard POS (defaults_pos.html).
"""
import os

from django.conf import settings

# order matters: this is the tab order
DOCS = {
    'billing': {
        'label': 'Billing', 'title': 'Billing', 'icon': 'bx-cart-alt', 'field': 'billing_temp',
        'path': 'item_pos/pos_billing/{shop}.html', 'suffix': '',
    },
    'inv_cancel': {
        'label': 'Inv Cancel', 'title': 'Invoice cancel', 'icon': 'bx-x-circle', 'field': 'inv_can_temp',
        'path': 'cancel_refund_due_collections/{shop}/invoice_cancel.html', 'suffix': 'invoice_cancel',
    },
    'item_cancel': {
        'label': 'Item Cancel', 'title': 'Item wise invoice cancel', 'icon': 'bx-list-minus', 'field': 'item_can_temp',
        'path': 'cancel_refund_due_collections/{shop}/item_wise_invoice_cancel.html', 'suffix': 'item_wise_invoice_cancel',
    },
    'refund_coll': {
        'label': 'Refund Coll.', 'title': 'Refund collection', 'icon': 'bx-undo', 'field': 'refund_coll_temp',
        'path': 'cancel_refund_due_collections/{shop}/refund_collection.html', 'suffix': 'refund_collection',
    },
    'due_coll': {
        'label': 'Due Coll.', 'title': 'Due collection', 'icon': 'bx-wallet', 'field': 'due_coll_temp',
        'path': 'cancel_refund_due_collections/{shop}/due_collections.html', 'suffix': 'due_collections',
    },
}

# order matters: this is the gallery order
SHOPS = {
    'pharmacy_store': {
        'name': 'Pharmacy',
        'desc': 'Medicine counter: scan a barcode or search by name, reward points for customers.',
        'features': ['Barcode scan', 'Search by name', 'Reward points'],
        'accent': '#0f766e', 'scan': True, 'chalan': False, 'dup_rate': False,
    },
    'board_store': {
        'name': 'Board Store',
        'desc': 'Board, laminate and hardware: duplicate rate column and delivery chalan with the bill.',
        'features': ['Duplicate rate', 'Delivery chalan', 'Carrying cost'],
        'accent': '#9a5b13', 'scan': False, 'chalan': True, 'dup_rate': True,
    },
    'grocery_store': {
        'name': 'Grocery',
        'desc': 'Fast counter: scan the barcode, search by name, reward points.',
        'features': ['Barcode scan', 'Search by name', 'Reward points'],
        'accent': '#c2410c', 'scan': True, 'chalan': False, 'dup_rate': False,
    },
    'sanitary_store': {
        'name': 'Sanitary',
        'desc': 'Sanitary and tiles: duplicate rate column and delivery chalan, like the board store.',
        'features': ['Duplicate rate', 'Delivery chalan', 'Carrying cost'],
        'accent': '#1d4ed8', 'scan': False, 'chalan': True, 'dup_rate': True,
    },
}

# "no template chosen": billing opens the standard POS, the other screens show "Templates Not Found"
DEFAULT_BILLING = {
    'name': 'Standard POS',
    'desc': 'The general billing screen, used when no shop type is chosen. Delivery chalan, no barcode scan.',
    'features': ['Delivery chalan', 'Extended stock'],
    'accent': '#475569', 'scan': False, 'chalan': True, 'dup_rate': False,
}


def _tpl_dir():
    try:
        return settings.TEMPLATES[0]['DIRS'][0]
    except (IndexError, KeyError, TypeError):
        return ''


def available(doc, shop):
    """the template file for this screen / shop type is on disk (same check the screens use)"""
    if doc not in DOCS or shop not in SHOPS:
        return False
    base = _tpl_dir()
    if not base:
        return True
    return os.path.isfile(os.path.join(base, DOCS[doc]['path'].format(shop=shop)))


def value(doc, shop):
    """what is stored in in_apps_templates for this screen / shop type ('' = default)"""
    if not shop:
        return ''
    suffix = DOCS[doc]['suffix']
    return f'{shop}/{suffix}' if suffix else shop


def shop_of(doc, val):
    """stored value -> shop type id ('' when empty or unknown)"""
    val = (val or '').strip()
    if not val:
        return ''
    shop = val.split('/', 1)[0]
    return shop if shop in SHOPS else val


def selected(rec):
    """{doc: shop} for one in_apps_templates row (or None)"""
    return {d: (shop_of(d, getattr(rec, info['field'])) if rec else '') for d, info in DOCS.items()}


def display(doc, val):
    """name for the org table"""
    shop = shop_of(doc, val)
    if not shop:
        return DEFAULT_BILLING['name'] if doc == 'billing' else 'Not chosen'
    if shop in SHOPS:
        return SHOPS[shop]['name']
    return val


def catalog():
    """sent to the page as JSON"""
    return {
        'docs': [{'id': d, 'label': i['label'], 'title': i['title'], 'icon': i['icon']} for d, i in DOCS.items()],
        'shops': [dict(id=s, available={d: available(d, s) for d in DOCS}, **info) for s, info in SHOPS.items()],
        'default_billing': DEFAULT_BILLING,
    }
