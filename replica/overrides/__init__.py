"""
Replica er nijer page/data view.

Replica router (/rep/v2/<url>) main URL resolve korar por, oi URL er name ekhane thakle
main view er bodole replica er ei view call kore. Main er code e kono change lage na.

Notun page add korte: ei folder e ekta py file e view likhe nicher OVERRIDES e
main url er name -> view jog korun.
"""
from . import module_setup, user_access

OVERRIDES = {
    # Module & Feature Setup: shudhu replica feature, ar oi feature er module/type
    'module_feature_setup': module_setup.module_feature_setup,
    # User Setup > Access modal: replica feature + Replica Access e save
    'access_manage': user_access.user_access_manage,
    'save_user_access': user_access.save_user_access,
}


def get_override(match):
    view = OVERRIDES.get(match.url_name)
    if view is not None:
        return view

    # Delivery Chalan, Sales/ Due/ Collection report, Bill Receipt: replica/backend er copy
    from replica.backend import get_backend
    view = get_backend(match.func)

    # POS bill save (board/ grocery/ pharmacy): DB te save na, localStorage e (replica/local_bill.py)
    from replica.local_bill import (SAVE_URL_NAMES, local_save_view, CHALAN_SAVE_NAMES, local_chalan_save_view,
                                    CHALAN_DELETE_NAMES, local_rollback_view)
    if match.url_name in SAVE_URL_NAMES:
        return local_save_view(view or match.func)
    # delivery chalan save (manual/ edit/ invoice chalan): DB te na, localStorage e
    if match.url_name in CHALAN_SAVE_NAMES:
        return local_chalan_save_view(view or match.func, match.url_name)
    # Cancel/ Due Coll./ Refund er 4 tab: DB te na, localStorage e
    from replica.local_bill import ACTION_URLS, local_action_view
    if match.url_name in ACTION_URLS:
        return local_action_view(view or match.func, match.url_name)
    # replica theke kono delete database e hoy na: delete URL ba DELETE request rollback (local_bill.py)
    from replica.local_bill import is_delete_url, no_delete_view
    if match.url_name in CHALAN_DELETE_NAMES or is_delete_url(match):
        return local_rollback_view(view or match.func)
    return no_delete_view(view or match.func)
