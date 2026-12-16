"""
Replica backend: main app er views er copy (ei folder e).

Replica router main URL resolve korar por, main view function ta jodi ei map e thake,
tahole main er function na call kore replica copy er same naam er function call kore.
Main er urls.py ba views.py change hoy na.

Notun app jog korte: main views.py copy kore ei folder e <app>_views.py rakhun
(relative import thakle app er naam diye likhun), tarpor nicher APPS e app er naam din.
"""
import importlib
import logging

logger = logging.getLogger(__name__)

APPS = ['deliver_chalan', 'sales_report', 'collection_report', 'select_bill_receipt',
        'refund_due_collection', 'item_pos', 'invoice_list']

# Kono app er shudhu kichu function replica copy theke chalate chaile ekhane din
# (app ekhane na thakle oi app er sob URL er function copy theke chole).
ONLY = {
    # /receipt/ (bill receipt print/ view), billing form er Load Inv., cash out info, return store list
    # carrying cost payment list ar delete modal (c_cost_amt 100 er beshi dekhabe na)
    'item_pos': {'receipt', 'posLoadInvoiceAPI', 'posCashoutInfoAPI', 'posReturnStoresAPI',
                 'getCarrierPaymentListsAPI', 'getDeleteCarryingCostPayModelAPI'},
}

_MAP = None


def _build():
    mapping = {}
    for app in APPS:
        try:
            main_urls = importlib.import_module(f'{app}.urls')
            copy = importlib.import_module(f'replica.backend.{app}_views')
        except Exception:
            logger.exception('replica backend: %s load hoy nai, main view cholbe', app)
            continue
        for pattern in getattr(main_urls, 'urlpatterns', []):
            func = getattr(pattern, 'callback', None)
            if func is None or getattr(func, '__module__', '') != f'{app}.views':
                continue  # onno module er view (jemon pdf.py) main thekei chole
            only = ONLY.get(app)
            if only is not None and func.__name__ not in only:
                continue
            replica_func = getattr(copy, func.__name__, None)
            if replica_func is not None:
                mapping[func] = replica_func
    return mapping


def get_backend(func):
    global _MAP
    if _MAP is None:
        _MAP = _build()
    return _MAP.get(func)
