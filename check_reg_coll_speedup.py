# Compare OLD (.bak) vs NEW code for every registered client: Balance + due invoices must be the same.
# Run from the storeapp folder:   python manage.py shell < check_reg_coll_speedup.py
import json, time, importlib.util, importlib.machinery
from django.test import RequestFactory
from django.contrib.auth import get_user_model
from item_pos.models import invoice_list
from registrations.models import in_registrations

def load(name, path, pkg):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    m = importlib.util.module_from_spec(spec); m.__package__ = pkg
    loader.exec_module(m); return m

old_reg = load('registrations._old_views', 'registrations/views.py.bak_before_reg_coll_speedup', 'registrations')
old_col = load('reg_client_collections._old_views', 'reg_client_collections/views.py.bak_before_reg_coll_speedup', 'reg_client_collections')
import registrations.views as new_reg, reg_client_collections.views as new_col

rf = RequestFactory(); user = get_user_model().objects.filter(is_active=True).first()
def js_balance(rows):
    a = b = c = d = 0.0; bal = 0.0
    for t in rows:
        a += float('nan') if t['op_debit_amt'] is None else float(t['op_debit_amt'])
        b += float('nan') if t['op_credit_amt'] is None else float(t['op_credit_amt'])
        c += float('nan') if t['trns_debit_amt'] is None else float(t['trns_debit_amt'])
        d += float('nan') if t['trns_credit_amt'] is None else float(t['trns_credit_amt'])
        bal = (a + c) - (b + d)
    return bal

bad = 0; t_old = t_new = 0.0; n = 0
pairs = invoice_list.objects.exclude(reg_id=None).values_list('org_id', 'branch_id', 'reg_id').distinct()
for org_id, branch_id, reg_id in pairs:
    n += 1
    q = {'reg_id': str(reg_id), 'org_id': str(org_id)}
    r = rf.get('/x/', q); r.user = user
    s = time.time(); o = json.loads(old_reg.getClientsTransactionsSummaryAPI(r).content); t_old += time.time() - s
    r = rf.get('/x/', dict(q, balance_only='1')); r.user = user
    s = time.time(); nb = json.loads(new_reg.getClientsTransactionsSummaryAPI(r).content)['balance']; t_new += time.time() - s
    r = rf.get('/x/', q); r.user = user
    nf = json.loads(new_reg.getClientsTransactionsSummaryAPI(r).content)
    ob = js_balance(o['combined_data'])
    if o != nf or ('%.2f' % ob) != ('%.2f' % (nb if nb is not None else float('nan'))):
        bad += 1; print('SUMMARY DIFF', reg_id, ob, nb)
    p = {'org_id': str(org_id), 'branch_id': str(branch_id), 'reg_id': str(reg_id)}
    r = rf.post('/x/', p); r.user = user
    s = time.time(); od = json.loads(old_col.getRegClientInvoiceDueStatusAPI(r).content); t_old += time.time() - s
    r = rf.post('/x/', p); r.user = user
    s = time.time(); nd = json.loads(new_col.getRegClientInvoiceDueStatusAPI(r).content); t_new += time.time() - s
    if od != nd:
        bad += 1; print('DUE INVOICE DIFF', reg_id, branch_id)
print('clients checked:', n, '| differences:', bad, '| old %.1fs  new %.1fs' % (t_old, t_new))
