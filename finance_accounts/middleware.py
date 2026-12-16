"""Cash gate. When an org turns on 'enforce cash session' (Accounts > Settings), the existing billing endpoints are
checked before they run, so no billing view had to be changed:

* sale / collection endpoints need: the previous day closed, today opened, and the cashier's own counter open;
* other money endpoints (expense, supplier / client payment, purchase, bank deposit, salary, loan) are refused only
  when today is already closed (or an older day is still open).
* exception (Accounts > Settings, 'Non-cash after Day Close'): after Day Close an admin may still save due / client /
  without-invoice collections and supplier / client payments paid fully by a non-cash pay mode (see afterclose.py).
* After Day Close (admin = is_admin / superuser, the shop owner): after the branch's Day Close the admin passes the gate on
  every screen (cash too); the request is marked After Day Close (stamp.set_after_close), so cash on hand is not touched,
  the cash limits are lifted and every saved row is written to the After Day Close register (afterclose.py). Every other
  POST (store transfer, stock reconciliation, delivery chalan, GRN approve ...) made while the day is closed is marked too.
"""
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import urlencode

from . import stamp
from .cashdesk import gate_message, cash_point_message, user_cash_points, branch_uses_cash_points, form_message, gate_cp, OWN_BRANCH_FORMS

SALE = {
    ('item_pos.views', 'saveBoardStoreInvoiceAPI'), ('item_pos.views', 'saveGroceryStoreInvoiceAPI'), ('item_pos.views', 'savePharmacyPOSManagerAPI'),
    ('refund_due_collection.views', 'saveDueCollectionAmountAPI'), ('refund_due_collection.views', 'saveRefundAmountAPI'),
    ('refund_due_collection.views', 'invoiceCancelAPI'), ('refund_due_collection.views', 'boardInvoiceCancelAPI'),
    ('refund_due_collection.views', 'updateInvoiceCancelAPI'), ('refund_due_collection.views', 'boardSaveItemWiseInvoiceCancelAPI'),
    ('reg_client_collections.views', 'saveRegClientDueCollectionAmtAPI'), ('reg_client_collections.views', 'saveWithoutInvoiceCollectionAPI'),
    ('post_order_update.views', 'updateSavePosBillAPI'),
}
CASH = {
    ('item_pos.views', 'addExpenseAPI'), ('item_pos.views', 'saveCarryingPaymentBillAPI'), ('item_pos.views', 'carryingCostPaymentsDtlDeleteAPI'),
    ('reg_client_collections.views', 'withoutInvCollectionDtlDeleteAPI'),
    ('clients_transection.views', 'saveregClientsPaymentTransactionAPI'), ('clients_transection.views', 'paymentDetailsDeleteAPI'),
    ('credit_management.views', 'saveSupplierPaymentTransactionAPI'),
    ('local_purchase.views', 'receiveLocalPurchaseStockAPI'), ('local_purchase.views', 'updateLocalPurchaseManagerAPI'),
    ('local_purchase_return.views', 'saveLocalpurchaseReturnedManagerAPI'),
    ('manual_return_receive.views', 'receiveManualReturnStockAPI'), ('manual_return_receive.views', 'updateReceiveManualReturnAPI'),
    ('G_R_N_with_without.views', 'receiveStockWogrnAPI'), ('G_R_N_with_without.views', 'edit_receiveStockWogrnAPI'),
    ('bank_statement.views', 'addBankStatementAPI'), ('bank_statement.views', 'saveDepositAtMainBranchStatementAPI'),
    ('bank_statement.views', 'saveReceivedDepositAtmainBranchAPI'), ('bank_statement.views', 'receiveBranchDepositAPI'),
    ('hrm.views', 'salary_add'), ('hrm.views', 'salary_edit'), ('hrm.views', 'salary_delete'),
    ('loan_management.views', 'loan_disbursement_create'), ('loan_management.views', 'loan_repayment_create'),
    ('loan_management.views', 'loan_update'), ('loan_management.views', 'loan_delete'),
    ('purchase_order.views', 'addPurchaseOrderGenerateAPI'), ('purchase_order.views', 'editUpdatePOManagerAPI'),
    ('po_receive.views', 'recievedPODetailsListAPI'), ('po_return.views', 'savePurchaseOrderReturnedAPI'), ('po_return_receive.views', 'savePOReturnReceivedAPI'),
    ('without_G_R_N_return.views', 'sumbit_grn_returned_detailsAPI'),
    ('credit_management.views', 'addCreditTransactionAPI'), ('clients_transection.views', 'saveOpBalanceTransactionAPI'),
}
# money pages (GET) that belong to one form; the page selector lists only the cash points set up for it
PAGE_FORM = {
    '/carrying_cost_payment_services': 'EXPENSE',
    '/reg_clients_payment_services': 'PAYMENT', '/supplier_client_payments_services': 'PAYMENT',
    '/reg_clients_collections_services': 'COLLECTION', '/without_inv_collection_services': 'COLLECTION',
    '/receive_stock_local_purchase': 'LOCAL_PURCHASE', '/local_purchase_return': 'LOCAL_PURCHASE',
    '/receive_new_manual_return': 'COLLECTION', '/add_receive_stock_withoutgrn': 'GRN',
    '/add_purchase_order': 'PURCHASE', '/received_purchase_order_details': 'PURCHASE', '/grn_return_details_api': 'GRN',
    '/supplier_opening_balance': 'PAYMENT', '/opening_balance_manager_services': 'PAYMENT',
}
PAGE_PREFIX = (('/edit_update_local_purchase/', 'LOCAL_PURCHASE'), ('/edit_pdate_receive_manual_return/', 'COLLECTION'),
               ('/edit_receive_stock_withoutgrn/', 'GRN'), ('/purchase_order_return/', 'PURCHASE'), ('/purchase_order_return_receive/', 'PURCHASE'),
               ('/update_purchase_order/', 'PURCHASE'))
PAGE_SUFFIX = (('/salary/add', 'SALARY'), ('/edit', 'SALARY'), ('/disbursement/create', 'LOAN'), ('/repayment/create', 'LOAN'))


def page_form(path):
    """The form (cash point setup) a money page belongs to; None when the page is not a money form."""
    p = path.rstrip('/')
    if p in PAGE_FORM:
        return PAGE_FORM[p]
    for k, f in PAGE_PREFIX:
        if path.startswith(k):
            return f
    for k, f in PAGE_SUFFIX:
        if p.endswith(k) and (k != '/edit' or '/salary/' in p):
            return f
    return None
# pages whose forms / modals carry their own Cash Point field (no page bar needed)
OWN_FIELD_PAGES = ('/rent_others_expense_list', '/bank_statement_list', '/deposit_in_branch_statement_list', '/deposit_rec_in_branch_statement_list', '/loan_list')
# which form (cash point setup) each money screen belongs to; billing / collections are 'COLLECTION'
FORM_OF = {}
for _k in SALE:
    FORM_OF[_k] = 'COLLECTION'
FORM_OF.update({
    ('reg_client_collections.views', 'withoutInvCollectionDtlDeleteAPI'): 'COLLECTION',
    ('manual_return_receive.views', 'receiveManualReturnStockAPI'): 'COLLECTION', ('manual_return_receive.views', 'updateReceiveManualReturnAPI'): 'COLLECTION',
    ('item_pos.views', 'addExpenseAPI'): 'EXPENSE', ('item_pos.views', 'saveCarryingPaymentBillAPI'): 'EXPENSE', ('item_pos.views', 'carryingCostPaymentsDtlDeleteAPI'): 'EXPENSE',
    ('clients_transection.views', 'saveregClientsPaymentTransactionAPI'): 'PAYMENT', ('clients_transection.views', 'paymentDetailsDeleteAPI'): 'PAYMENT',
    ('credit_management.views', 'saveSupplierPaymentTransactionAPI'): 'PAYMENT',
    ('local_purchase.views', 'receiveLocalPurchaseStockAPI'): 'LOCAL_PURCHASE', ('local_purchase.views', 'updateLocalPurchaseManagerAPI'): 'LOCAL_PURCHASE',
    ('local_purchase_return.views', 'saveLocalpurchaseReturnedManagerAPI'): 'LOCAL_PURCHASE',
    ('G_R_N_with_without.views', 'receiveStockWogrnAPI'): 'GRN', ('G_R_N_with_without.views', 'edit_receiveStockWogrnAPI'): 'GRN',
    ('bank_statement.views', 'addBankStatementAPI'): 'BANK', ('bank_statement.views', 'saveDepositAtMainBranchStatementAPI'): 'BANK',
    ('bank_statement.views', 'saveReceivedDepositAtmainBranchAPI'): 'BANK', ('bank_statement.views', 'receiveBranchDepositAPI'): 'BANK',
    ('hrm.views', 'salary_add'): 'SALARY', ('hrm.views', 'salary_edit'): 'SALARY', ('hrm.views', 'salary_delete'): 'SALARY',
    ('loan_management.views', 'loan_disbursement_create'): 'LOAN', ('loan_management.views', 'loan_repayment_create'): 'LOAN',
    ('loan_management.views', 'loan_update'): 'LOAN', ('loan_management.views', 'loan_delete'): 'LOAN',
    ('purchase_order.views', 'addPurchaseOrderGenerateAPI'): 'PURCHASE', ('purchase_order.views', 'editUpdatePOManagerAPI'): 'PURCHASE',
    ('po_receive.views', 'recievedPODetailsListAPI'): 'PURCHASE', ('po_return.views', 'savePurchaseOrderReturnedAPI'): 'PURCHASE',
    ('po_return_receive.views', 'savePOReturnReceivedAPI'): 'PURCHASE', ('without_G_R_N_return.views', 'sumbit_grn_returned_detailsAPI'): 'GRN',
    ('credit_management.views', 'addCreditTransactionAPI'): 'PAYMENT', ('clients_transection.views', 'saveOpBalanceTransactionAPI'): 'PAYMENT',
})
# the three save-bill screens: the bill must name a cash point the user has access to
BILL_SAVE = {('item_pos.views', 'saveBoardStoreInvoiceAPI'), ('item_pos.views', 'saveGroceryStoreInvoiceAPI'), ('item_pos.views', 'savePharmacyPOSManagerAPI')}
# billing screens: opening one while the day is not ready sends the user to Day Close (or Cash Session) and back
PAGES = {('item_pos.views', 'item_posAPI')}
# "cash on hand" figure shown beside the Cash pay mode (the page refuses a cash payment / refund above it): after Day Close
# an admin gets no figure, so the page does not limit the cash (it does not come out of the counted drawer)
COH_APIS = {('credit_management.views', 'getSupplierCashOnHandAPI'), ('clients_transection.views', 'getRegClientCashOnHandAPI'),
            ('reg_client_collections.views', 'getRegClientCollCashOnHandAPI')}
# POSTs never marked After Day Close (Day Close itself, cash points, journals, login / logout, Django admin)
AC_EXEMPT_MODULES = ('finance_accounts', 'django', 'user_auth')
# After Day Close the admin may add new entries, but an earlier money entry can not be edited or deleted on these screens
# (the closed day must stay exactly as it was counted): they stay locked, as before, until the day is reopened
AC_LOCKED = {
    ('item_pos.views', 'carryingCostPaymentsDtlDeleteAPI'), ('reg_client_collections.views', 'withoutInvCollectionDtlDeleteAPI'),
    ('clients_transection.views', 'paymentDetailsDeleteAPI'), ('local_purchase.views', 'updateLocalPurchaseManagerAPI'),
    ('manual_return_receive.views', 'updateReceiveManualReturnAPI'), ('G_R_N_with_without.views', 'edit_receiveStockWogrnAPI'),
    ('hrm.views', 'salary_edit'), ('hrm.views', 'salary_delete'), ('loan_management.views', 'loan_update'),
    ('loan_management.views', 'loan_delete'), ('purchase_order.views', 'editUpdatePOManagerAPI'),
}
AC_LOCKED_MSG = ('Today is already closed. After Day Close you can add new entries, but an earlier entry can not be edited or '
                 'deleted (the closed day must stay as it was counted). Reopen the day in Accounts > Day Close to change it.')
# field names the billing screens use for the branch / org of the entry (POS posts 'branchs', due collection 'branch_id_due' ...)
BRANCH_FIELDS = ('branchs', 'branch_id', 'branch_id_due', 'branch_id_can', 'branch_id_itmcan', 'input_branchs', 'id_branch',
                 'filter_branch', 'branch', 'branch_ids', 'sub_branch', 'main_branch')
ORG_FIELDS = ('org', 'org_id', 'org_id_due', 'org_id_can', 'org_id_itmcan', 'input_org', 'org_select', 'org_due_bil',
              'filter_org', 'id_org', 'org_ids')
INVOICE_FIELDS = ('can_searchID', 'searchID', 'inv_id', 'invoice_id')
# screens whose form posts more than one branch: the branch whose cash the entry moves is read first. Deposit Received at
# Sub Branch posts sub_branch (the sender) and main_branch (the receiver): the money comes into the main branch's cash, so
# the cash point, Day Close and After Day Close are those of the main branch, not of the sub branch
BRANCH_FIELDS_OF = {
    ('bank_statement.views', 'saveReceivedDepositAtmainBranchAPI'): ('main_branch',),
}


def _first(data, names):
    for n in names:
        try:
            v = data.get(n)
        except Exception:
            v = None
        if v not in (None, '') and str(v).strip().isdigit():
            return int(str(v).strip())
    return None


def _payload(request):
    """Form fields, or for JSON posts the top level plus the first row of any list in it (due collection sends a list)."""
    if 'json' in (request.content_type or ''):
        import json
        try:
            body = json.loads(request.body or b'{}')
        except Exception:
            return [{}]
        out = [body] if isinstance(body, dict) else []
        for v in (body.values() if isinstance(body, dict) else [body]):
            if isinstance(v, list) and v and isinstance(v[0], dict):
                out.append(v[0])
        return out or [{}]
    try:
        return [request.POST]
    except Exception:
        return [{}]


def scope_of(request, key=None):
    """(org_id, branch_id) the entry is for: the branch posted by the screen, else the invoice's branch, else the user's."""
    user = request.user
    parts = _payload(request)
    fields = BRANCH_FIELDS_OF.get(key, ()) + BRANCH_FIELDS
    branch_id = next((b for b in (_first(d, fields) for d in parts) if b), None)
    org_id = next((o for o in (_first(d, ORG_FIELDS) for d in parts) if o), None)
    if not branch_id:
        inv = next((i for i in (_first(d, INVOICE_FIELDS) for d in parts) if i), None)
        if inv:
            from item_pos.models import invoice_list
            row = invoice_list.objects.filter(inv_id=inv).values('branch_id', 'org_id').first()
            if row:
                branch_id, org_id = row['branch_id'], org_id or row['org_id']
    if not branch_id:
        branch_id = getattr(user, 'branch_id', None)
    if branch_id:
        from organizations.models import branchslist
        org_id = branchslist.objects.filter(branch_id=branch_id).values_list('org_id', flat=True).first() or org_id
    return org_id or getattr(user, 'org_id', None), branch_id


# salary / loan edit and delete: the row (view kwarg pk) names the branch of its cash, see row_scope
ROW_SCOPE = {('hrm.views', 'salary_edit'): ('hrm', 'employeesalary'), ('hrm.views', 'salary_delete'): ('hrm', 'employeesalary'),
             ('loan_management.views', 'loan_update'): ('loan_management', 'LoanTransaction'),
             ('loan_management.views', 'loan_delete'): ('loan_management', 'LoanTransaction')}


def row_scope(key, view_kwargs):
    """(org_id, branch_id, cash point) of the salary / loan row being edited or deleted: the branch it was paid from
    (payment_branch_id = the payer's branch; older rows without it: branch_id). None for every other view."""
    label = ROW_SCOPE.get(key)
    pk = (view_kwargs or {}).get('pk')
    if not label or not pk:
        return None
    try:
        from django.apps import apps
        r = apps.get_model(*label).objects.filter(pk=pk).values('org_id', 'branch_id', 'payment_branch_id', 'cash_point_ref').first()
    except Exception:
        return None
    if not r or not (r['payment_branch_id'] or r['branch_id']):
        return None
    b = r['payment_branch_id'] or r['branch_id']
    from organizations.models import branchslist
    org = branchslist.objects.filter(branch_id=b).values_list('org_id', flat=True).first() or r['org_id']
    return org, b, (str(r['cash_point_ref']) if r['cash_point_ref'] else None)


_ROUTES = []


def money_routes():
    """[(url text, view key)] of every cash view that has a plain url, found once from the project's url patterns."""
    if _ROUTES:
        return _ROUTES
    from django.urls import get_resolver
    keys = set(CASH) | set(SALE)

    def walk(patterns, prefix):
        for p in patterns:
            route = prefix + str(p.pattern)
            if hasattr(p, 'url_patterns'):
                walk(p.url_patterns, route)
                continue
            cb = getattr(p, 'callback', None)
            k = (getattr(cb, '__module__', ''), getattr(cb, '__name__', ''))
            if k in keys:
                r = route.split('<')[0].lstrip('^').rstrip('$')
                if r and len(r) > 3:
                    _ROUTES.append(('/' + r.lstrip('/'), k))
    try:
        walk(get_resolver().url_patterns, '')
    except Exception:
        pass
    if not _ROUTES:
        _ROUTES.append(('\0never', ('', '')))
    return _ROUTES


# Cash Point picker kept in step with the Branch field (multi-branch staff only), see add_cp_branch
STAFF_SYNC_JS = r"""<script>(function(){
var D=__DATA__,busy=false;
function isBranch(el){return el&&el.tagName==='SELECT'&&el.id!=='fa-cp-pick'&&el.name!=='cash_point_ref'&&(el.id==='id_branchs'||D.bf.indexOf(el.name)>=0);}
function visible(el){return !!(el.offsetWidth||el.offsetHeight||el.getClientRects().length);}
function cpSelects(){return Array.prototype.slice.call(document.querySelectorAll('select[name=cash_point_ref],select#fa-cp-pick,select#cash_point'));}
function cpOf(o){return o.getAttribute('data-cp')||(o.parentNode&&o.parentNode.id==='cash_point'?'':o.value);}
function pickBranch(list){var best=null;for(var i=0;i<list.length;i++){var b=list[i];if(!isBranch(b)||!b.value||!D.bn[b.value]&&!/^\d+$/.test(b.value))continue;if(visible(b))return b.value;if(best===null)best=b.value;}return best;}
function branchFor(sel){var box=sel.closest('form,.modal');var v=box?pickBranch(box.querySelectorAll('select')):null;
  if(!v)v=pickBranch(document.querySelectorAll('select'));return v||D.home;}
function capture(sel){sel._faAll=Array.prototype.map.call(sel.options,function(o){return o.cloneNode(true)});sel._faSig=sig(sel);}
function sig(sel){return Array.prototype.map.call(sel.options,function(o){return o.value+'|'+o.text}).join('~');}
function fire(sel){if(window.jQuery)jQuery(sel).trigger('change');else sel.dispatchEvent(new Event('change',{bubbles:true}));}
function refilter(sel,force){
  if(!sel._faAll||sig(sel)!==sel._faSig)capture(sel);   // the page refilled the list itself: take the new list as the full list
  var b=String(branchFor(sel)||'');if(!force&&sel._faB===b)return;sel._faB=b;
  var keep=[],has=false;sel._faAll.forEach(function(o){var cp=cpOf(o);if(cp&&D.cp[cp]){if(D.cp[cp]===b){keep.push(o);has=true;}}else if(!cp&&o.value!==''){keep.push(o);}});
  var old=sel.value;busy=true;sel.innerHTML='';
  if(!has){var ph=document.createElement('option');ph.value='';ph.text='No cash point of '+(D.bn[b]||'this branch')+' given to you';sel.appendChild(ph);}
  keep.forEach(function(o){sel.appendChild(o.cloneNode(true))});
  var pick=null;for(var i=0;i<sel.options.length;i++){if(sel.options[i].value===old&&old!==''){pick=sel.options[i];break;}}
  if(!pick)for(var j=0;j<sel.options.length;j++){if(sel.options[j].defaultSelected){pick=sel.options[j];break;}}
  if(!pick&&sel.options.length)pick=sel.options[0];if(pick)pick.selected=true;
  sel._faSig=sig(sel);busy=false;
  if(sel.value!==old)fire(sel);
}
function run(force){if(busy)return;cpSelects().forEach(function(s){try{refilter(s,force)}catch(e){}});}
document.addEventListener('change',function(e){if(isBranch(e.target))setTimeout(function(){run(true)},0);},true);
if(window.jQuery)jQuery(document).on('change','select',function(){if(isBranch(this))setTimeout(function(){run(true)},0);});
function start(){run(true);new MutationObserver(function(){if(!busy)setTimeout(function(){run(false)},0);}).observe(document.body,{childList:true,subtree:true});
  setInterval(function(){run(false)},800);}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();</script>"""


def _cdc_mode(m):
    try:
        from .closedday import set_mode
        set_mode(m)
    except Exception as e:
        print('closed day correction mode error:', e)


class CashGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        stamp.set_after_close(None)
        _cdc_mode(None)
        try:
            response = self.get_response(request)
        finally:
            stamp.set_current(None)
            stamp.set_after_close(None)
            _cdc_mode(None)
        try:
            response = self.add_branch_lock(request, response)
        except Exception:
            pass
        try:
            response = self.add_selector(request, response)
        except Exception:
            pass
        try:
            response = self.add_cp_branch(request, response)   # after the page bar, so it is kept in step too
        except Exception:
            pass
        return response

    def add_cp_branch(self, request, response):
        """Multi-branch staff only (cash points given in more than one branch). On every page with a Cash Point picker (billing
        #cash_point, the page bar #fa-cp-pick, the forms' cash_point_ref fields) the picker only offers the cash points of the
        Branch picked in the same form, and follows it when the Branch changes. The server checks each entry against its own
        branch (process_view), so a bill / payment is always counted at a cash point of the branch it is saved for."""
        user = getattr(request, 'user', None)
        if (request.method != 'GET' or response.status_code != 200 or not user or not user.is_authenticated
                or not (user.is_staff or user.is_superuser) or 'text/html' not in response.get('Content-Type', '')
                or getattr(response, 'streaming', False) or response.has_header('Content-Disposition')
                or request.path.lower().startswith(('/accounts/', '/static', '/media', '/admin'))
                or request.headers.get('x-requested-with') == 'XMLHttpRequest'):
            return response
        body = response.content
        i = body.rfind(b'</body>')
        if i < 0 or (b'cash_point' not in body and b'fa-cp-pick' not in body):
            return response
        from .cashdesk import staff_cp_branches
        # Salary / Loan pages: no syncing with the Branch field (that is the employee's branch; the cash is the user's branch)
        pf = page_form(request.path.lower()) or ('LOAN' if request.path.lower().startswith('/loan_list') else None)
        cpb = staff_cp_branches(user, pf)
        if not cpb:
            return response
        import json
        from organizations.models import branchslist
        bn = dict(branchslist.objects.filter(branch_id__in=set(cpb.values())).values_list('branch_id', 'branch_name'))
        data = json.dumps({'cp': {str(k): str(v) for k, v in cpb.items()}, 'bn': {str(k): v for k, v in bn.items()},
                           'home': str(getattr(user, 'branch_id', '') or ''), 'bf': list(BRANCH_FIELDS)}).replace('</', '<\\/')
        js = STAFF_SYNC_JS.replace('__DATA__', data)
        response.content = body[:i] + js.encode('utf-8') + body[i:]
        if response.has_header('Content-Length'):
            response['Content-Length'] = str(len(response.content))
        return response

    def add_branch_lock(self, request, response):
        """Billing page: branches whose day is not ready (closed / not opened) can not be picked in the Branch list
        (#id_branchs); the first ready branch is picked instead. The list is filled by ajax, so it is watched."""
        blocked = getattr(request, '_fa_blocked_branches', None)
        if not blocked or response.status_code != 200 or 'text/html' not in response.get('Content-Type', ''):
            return response
        import json
        body = response.content
        i = body.rfind(b'</body>')
        if i < 0:
            return response
        data = json.dumps({str(k): v for k, v in blocked.items()}).replace('</', '<\\/')
        js = ('<script>(function(){var B=%s,busy=false;'
              'function lbl(m){return m.indexOf("cash counter")>=0?" (open your Cash Session)":(m.indexOf("is not closed")>=0?" (previous day not closed)":'
              '(m.indexOf("already closed")>=0?" (day closed)":(m.indexOf("not opened")>=0?" (day not opened)":" (not ready)")))}'
              'function fix(){var s=document.getElementById("id_branchs");if(!s||busy)return;busy=true;var first=null,changed=false;'
              'for(var i=0;i<s.options.length;i++){var o=s.options[i],m=B[o.value];'
              'if(m){if(!o.disabled){o.disabled=true;o.title=m;if(o.text.indexOf(" (")<0)o.text+=lbl(m);}}'
              'else if(o.value&&first===null)first=o;}'
              'if(B[s.value]&&first){s.value=first.value;changed=true;}busy=false;'
              'if(changed){if(window.jQuery)jQuery(s).trigger("change");else s.dispatchEvent(new Event("change",{bubbles:true}));'
              'if(window.toastr)toastr.info("That branch can not be billed today. Switched to "+first.text+".","Branch");}}'
              'function watch(){var s=document.getElementById("id_branchs");if(!s)return;fix();new MutationObserver(fix).observe(s,{childList:true});'
              's.addEventListener("change",function(){if(B[s.value]){if(window.toastr)toastr.error(B[s.value],"Branch");fix();}});}'
              'if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",watch);else watch();})();</script>') % data
        response.content = body[:i] + js.encode('utf-8') + body[i:]
        if response.has_header('Content-Length'):
            response['Content-Length'] = str(len(response.content))
        return response

    def add_selector(self, request, response):
        """'Cash Point' picker at the top of every money screen (a page whose forms post to a cash view), in line with the page."""
        user = getattr(request, 'user', None)
        if request.method != 'GET' or response.status_code != 200 or not user or not user.is_authenticated:
            return response
        path = request.path.lower()
        if path.startswith(('/accounts/', '/item_pos_billing', '/due_refund_cancel_services') + OWN_FIELD_PAGES + ('/static', '/media', '/admin')) or request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return response
        if 'text/html' not in response.get('Content-Type', '') or getattr(response, 'streaming', False) or response.has_header('Content-Disposition'):
            return response
        body = response.content
        i = body.rfind(b'</body>')
        if i < 0 or b'id="fa-cp-bar"' in body:
            return response
        branch_id = getattr(user, 'branch_id', None)
        from .cashdesk import staff_cp_branches, staff_cash_points
        form = page_form(path)
        if not form:
            return response
        multi = staff_cp_branches(user, form)   # multi-branch staff: every branch's cash points (add_cp_branch shows the picked branch's); never on Salary / Loan
        if not multi and not branch_uses_cash_points(branch_id):
            return response
        cps = staff_cash_points(user, form) if multi else user_cash_points(user, branch_id, form)
        if not cps:
            from .cashdesk import FORM_LABEL
            note = ('<div id="fa-cp-bar" style="position:fixed;top:70px;right:16px;z-index:9999;background:#fff7ed;border:1px solid #fdba74;'
                    'border-radius:10px;padding:6px 12px;font-size:13px;color:#9a3412">No cash point for <b>%s</b> is assigned to you '
                    '(Cash Points &gt; Users).</div>' % FORM_LABEL.get(form, form))
            j = body.rfind(b'</body>')
            response.content = body[:j] + note.encode('utf-8') + body[j:]
            if response.has_header('Content-Length'):
                response['Content-Length'] = str(len(response.content))
            return response
        text = body.decode('utf-8', 'ignore')
        from django.utils.html import escape
        import re
        chosen = request.COOKIES.get('fa_cp', '')
        opts = ''.join('<option value="%s"%s>%s</option>' % (c.pk, ' selected' if str(c.pk) == chosen else '', escape(c.name)) for c in cps)
        html = (
            '<div id="fa-cp-bar" style="display:flex;justify-content:flex-end;align-items:center;gap:8px;padding:6px 14px 0;white-space:nowrap">'
            '<span style="display:inline-block;width:auto!important;white-space:nowrap!important;margin:0;padding:0;font-size:14px;line-height:34px;font-weight:600;color:#0f766e">Cash Point</span>'
            '<select id="fa-cp-pick" class="form-select form-select-sm" style="width:auto;min-width:170px;height:34px;margin:0" '
            'onchange="document.cookie=\'fa_cp=\'+this.value+\';path=/;max-age=86400;samesite=lax\'">%s</select></div>'
            '<script>(function(){var s=document.getElementById("fa-cp-pick");if(s){'
            'document.cookie="fa_cp="+s.value+";path=/;max-age=86400;samesite=lax";}})();</script>'
            '<script>function faPlace(){var b=document.getElementById("fa-cp-bar");if(!b)return;'
            'var h=null,hs=document.querySelectorAll("main h1,main h2,main h3,.main-content h1,.main-content h2");'
            'for(var i=0;i<hs.length;i++){if(!b.contains(hs[i])&&hs[i].offsetParent!==null){h=hs[i];break;}}'
            'if(!h)return;var f=h.parentElement,k=0;while(f&&k<5&&f.tagName!=="MAIN"){var fs=getComputedStyle(f);if(fs.display.indexOf("flex")>=0&&f.children.length>=2&&f.getBoundingClientRect().width>400&&!f.lastElementChild.contains(h)){'
            'var l=f.lastElementChild,mr="12px";if(/absolute|fixed/.test(getComputedStyle(l).position)){var bt=l.querySelector("button,a")||l;mr=Math.max(12,f.getBoundingClientRect().right-bt.getBoundingClientRect().left+12)+"px";}else if(getComputedStyle(l).display.indexOf("flex")>=0&&l.children.length>=1){b.style.cssText="display:flex;align-items:center;gap:8px;white-space:nowrap;margin:0 12px 0 0;flex:0 0 auto";l.insertBefore(b,l.firstElementChild);return;}else{l.style.marginLeft="0";}'
            'b.style.cssText="display:flex;align-items:center;gap:8px;white-space:nowrap;margin:0 "+mr+" 0 auto;align-self:center";f.insertBefore(b,l);return;}f=f.parentElement;k++;}'
            'var c=h.parentElement,box=null;'
            'while(c&&c.tagName!=="MAIN"&&c.tagName!=="BODY"){var r=c.getBoundingClientRect(),st=getComputedStyle(c);'
            'if(r.width>300&&r.height>=50&&r.height<260&&(parseFloat(st.borderTopLeftRadius)>0||/card|head|hero|banner/i.test(c.className))){box=c;break;}c=c.parentElement;}'
            'if(!box)return;'
            'if(getComputedStyle(box).position==="static")box.style.position="relative";'
            'b.style.cssText="position:absolute;right:24px;top:50%%;transform:translateY(-50%%);display:flex;align-items:center;gap:8px;padding:0;white-space:nowrap;z-index:5";'
            'box.appendChild(b);}window.addEventListener("load",faPlace);</script>' % opts)
        mm = re.search(r'<main\b[^>]*>', text)
        if mm:      # in line: at the top of the page content
            text = text[:mm.end()] + html + text[mm.end():]
        else:       # no <main>: a small bar fixed at the top right
            html = html.replace('display:flex;justify-content:flex-end', 'position:fixed;top:8px;right:16px;z-index:9999;background:#fff;border:1px solid #cbd5e1;border-radius:10px;display:flex;justify-content:flex-end', 1)
            j = text.rfind('</body>')
            text = text[:j] + html + text[j:]
        response.content = text.encode('utf-8')
        if response.has_header('Content-Length'):
            response['Content-Length'] = str(len(response.content))
        return response

    def process_exception(self, request, exception):
        """Cash salary / loan more than the cash on hand (cashguard.CashShort): a clear error, not a server error."""
        try:
            from .cashguard import CashShort
        except Exception:
            return None
        if not isinstance(exception, CashShort):
            return None
        msg = str(exception)
        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'json' in request.headers.get('accept', ''):
            return JsonResponse({'success': False, 'status': 'failed', 'message': msg, 'errmsg': msg, 'error': msg,
                                 'errors': {'__all__': [msg]}, 'cash_short': True}, status=400)
        messages.warning(request, msg)
        return redirect(request.META.get('HTTP_REFERER') or request.path)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not getattr(request, 'user', None) or not request.user.is_authenticated:
            return None
        key = (getattr(view_func, '__module__', ''), getattr(view_func, '__name__', ''))
        if request.method == 'GET' and key in PAGES:
            return self.page_gate(request)
        if request.method == 'GET' and key in COH_APIS:
            return self.coh_after_close(request)
        if request.method != 'POST':
            return None
        kind = 'sale' if key in SALE else ('cash' if key in CASH else None)
        if kind is None:
            self.mark_after_close(request, key)
            return None
        user = request.user
        org_id, branch_id = scope_of(request, key)
        cpref = request.POST.get('cash_point_ref')
        posted = cpref
        row = row_scope(key, view_kwargs)
        if row or FORM_OF.get(key) in OWN_BRANCH_FORMS:
            # salary / loan of an earlier day: 'fix' (default, a wrong entry put right on its own date) or 'today'
            # (money changes hands today: counted today as Previous Day Salary / Loan Correction), from the edit form
            _cdc_mode(request.POST.get('cdc_mode') or 'fix')
        if row:
            # edit / delete of a salary / loan row: checked against the branch the row was paid from (payment_branch_id),
            # not the employee's branch posted by the form; the row keeps its cash point
            org_id, branch_id, cpref = row
            posted = None
        elif FORM_OF.get(key) in OWN_BRANCH_FORMS and getattr(user, 'branch_id', None):
            # new salary / loan: paid from the user's own branch (payment_branch_id = user's branch), whatever branch the
            # employee works in; so the cash point, Day Close and After Day Close are those of the user's branch
            from organizations.models import branchslist
            branch_id = user.branch_id
            org_id = branchslist.objects.filter(branch_id=branch_id).values_list('org_id', flat=True).first() or getattr(user, 'org_id', None) or org_id
        if not cpref and key not in BILL_SAVE:
            ck = request.COOKIES.get('fa_cp', '')   # cash point picked in the page selector (only if the user really has it)
            if ck.isdigit() and branch_id and any(str(c.pk) == ck for c in user_cash_points(user, branch_id, FORM_OF.get(key))):
                cpref = ck
        msg = None
        if key in BILL_SAVE:
            msg = cash_point_message(user, branch_id, cpref, request.POST.get('cash_point'))
        form = FORM_OF.get(key)
        if posted and key not in BILL_SAVE and branch_id and branch_uses_cash_points(branch_id) and form \
                and not any(str(c.pk) == str(posted) for c in user_cash_points(user, branch_id, form)):
            msg = 'That cash point is not set up for this form, or you have no access to it.'
        if not msg and key not in BILL_SAVE:
            msg = form_message(user, branch_id, form)
        if not msg and kind == 'sale':
            from .cashdesk import auto_open_session
            auto_open_session(user, org_id, branch_id)   # no separate Cash Session step for the cashier
        if not msg:
            msg = gate_message(user, org_id, branch_id, kind, cpref, form)
            if msg:
                # After Day Close: the admin (shop owner) may do every job after the branch's Day Close; the entry is marked
                # After Day Close and stays out of cash on hand / the Day Close figures (afterclose.py)
                from . import afterclose
                if afterclose.is_admin(user) and afterclose.closed_day(branch_id):
                    if key in AC_LOCKED:
                        msg = AC_LOCKED_MSG
                    elif afterclose.start(user, org_id, branch_id, key):
                        msg = None
            if msg:
                # Accounts > Settings 'Non-cash after Day Close': an admin may still save a collection / payment of the
                # day after Day Close when every pay mode line is non-cash; one Cash line refuses the whole entry
                from . import afterclose
                if afterclose.applies(user, org_id, branch_id, key):
                    msg = afterclose.noncash_message(request, key)
        if not msg:
            if key not in BILL_SAVE and branch_id:
                from .cashdesk import gate_cp
                stamp.set_current(gate_cp(user, branch_id, cpref, form) or None)
            return None
        ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'json' in request.headers.get('accept', '') or request.path.lower().endswith('api/')
        if not ajax and key[0] in ('hrm.views', 'loan_management.views'):
            messages.error(request, msg)
            return redirect(request.META.get('HTTP_REFERER') or '/')
        # no 'msg' key: many screens read resp.msg as "saved" (toastr.success + reload), which hid the refusal
        return JsonResponse({'status': 'failed', 'success': False, 'errmsg': msg, 'error': msg, 'message': msg, 'cash_gate': True})

    def mark_after_close(self, request, key):
        """Any other POST made while the branch's day is closed (store transfer, stock reconciliation, delivery chalan, GRN
        approve, opening stock ...): mark it After Day Close, so what it saves is written to the register."""
        try:
            if not key[0] or key[0].startswith(AC_EXEMPT_MODULES):
                return
            from . import afterclose
            if not afterclose.is_admin(request.user):
                return   # only the admin's work after Day Close is marked; everyone else works exactly as before
            if 'multipart' in (request.content_type or ''):
                # file uploads: the body is not read here (the view reads it); the branch is the user's own
                org_id, branch_id = getattr(request.user, 'org_id', None), getattr(request.user, 'branch_id', None)
            else:
                org_id, branch_id = scope_of(request)
            if branch_id:
                afterclose.start(request.user, org_id, branch_id, key)
        except Exception as e:
            print('After Day Close mark error:', e)

    def coh_after_close(self, request):
        try:
            from . import afterclose
            b = request.GET.get('branch_id')
            if afterclose.is_admin(request.user) and b and str(b).isdigit() and afterclose.closed_day(int(b)):
                return JsonResponse({'success': False, 'on_hand_cash': None, 'after_close': True})
        except Exception:
            pass
        return None

    def page_gate(self, request):
        user = request.user
        org_id, branch_id = scope_of(request)
        asked = _first(request.GET, BRANCH_FIELDS)   # billing opened for a named branch (?branch=...)
        can_pick = user.is_superuser or not getattr(user, 'branch_id', None)
        if asked and (can_pick or asked == getattr(user, 'branch_id', None)):
            from organizations.models import branchslist
            branch_id = asked
            org_id = branchslist.objects.filter(branch_id=asked).values_list('org_id', flat=True).first() or org_id
        from . import afterclose
        admin = afterclose.is_admin(user)

        def gm(b):
            m = gate_message(user, org_id, b, 'sale')
            if m and admin and afterclose.closed_day(b):
                return None   # After Day Close: the admin may still bill (each save is checked and marked in process_view)
            return None if (m and 'cash counter' in m) else m   # the counter opens by itself at the first sale
        msg = gm(branch_id)
        if can_pick and not asked and org_id:
            # a user who works for several branches picks the branch inside the billing page: open the page when any of
            # them is ready today, and lock the branches that are not ready in the page's Branch list (add_branch_lock).
            # Every bill save is still checked against its own branch (process_view above).
            from organizations.models import branchslist
            blocked, any_ok = {}, False
            for b in branchslist.objects.filter(org_id=org_id, is_active=True).values_list('branch_id', flat=True):
                m = msg if b == branch_id else gm(b)
                if m:
                    blocked[b] = m
                else:
                    any_ok = True
            if any_ok:
                request._fa_blocked_branches = blocked
                return None
        if not msg:
            return None
        target = 'fa_cash_session' if 'Cash Session' in msg else 'fa_day_close'
        messages.warning(request, msg + ' You will go back to billing after that.')
        q = {'org': org_id or '', 'branch': branch_id or '', 'next': request.get_full_path()}
        return redirect(reverse(target) + '?' + urlencode(q))
