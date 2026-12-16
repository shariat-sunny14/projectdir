"""Entries behind each line of the Collections report (Mobile Bank / Bank / Cash Collection Descriptions).

Used only to SHOW which bills / payments make up a line when the user clicks it
(templates/sales_coll_report/_desc_grid.html). It reads the same querysets the report already built in
views.collectionsReportAPI and does not change any figure of the report.

Result: {json_key_of_the_line: [{'no', 'date', 'name', 'note', 'mode', 'amt'}, ...]}  (mode = pay mode shown in the popup)
"""
from item_pos.exps_paymode import mode_kind, EXPS_PAY_MODE_NAMES

MB = {'5': 'Bkash', '6': 'Nagad', '7': 'Upay', '8': 'UCash'}
BK = {'2': 'Cheque', '3': 'Debit Card', '4': 'Credit Card', '9': 'Bank Deposit'}


def _d(v):
    try:
        return v.strftime('%Y-%m-%d')
    except Exception:
        return str(v or '')


def _s(*vals):
    for v in vals:
        if v not in (None, '', '-'):
            return str(v)
    return ''


def _r(v):
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def _kind(mode):   # '1' cash, '5'..'8' mobile bank, '2','3','4','9' bank
    m = str(mode).strip()
    return 'cash' if m == '1' else ('mb' if m in MB else ('bank' if m in BK else ''))


def _mname(v):
    """Pay mode name of a code '1'..'9'; a text value (e.g. Bank Statement pay method) as it is; empty = Cash (old rows)."""
    t = str(v if v is not None else '').strip()
    return EXPS_PAY_MODE_NAMES.get(t) or t or 'Cash'


def _add(out, key, row):
    if row['amt']:
        out.setdefault(key, []).append(row)


def build(collections_by_inv_id, without_inv_coll, reg_client_payment, supplier_client_payment, other_rent_exp,
          carrying_cost_payment, salary_qs, loan_disb_qs, loan_repay_qs, local_purchases, local_purchasedtls, lp_returndtls,
          manual_return_rec, manu_return_recdtls, bank_deposits, submit_main_branch, deposit_rec_sub_branch):
    out = {}

    # ---- bills: per pay mode (same keys the report adds up) ----
    coll = [('total_bkash_coll_amt', 'grand_bkash_coll_amt'), ('total_nagad_coll_amt', 'grand_nagad_coll_amt'),
            ('total_upay_coll_amt', 'grand_upay_coll_amt'), ('total_ucash_coll_amt', 'grand_ucash_coll_amt'),
            ('total_check_coll_amt', 'grand_cheque_coll_amt'), ('total_debit_coll_amt', 'grand_debit_card_coll_amt'),
            ('total_credit_coll_amt', 'grand_credit_card_coll_amt'), ('bank_deposit_coll_amt', 'grand_bank_deposit_coll_amt'),
            ('total_bkash_refund_amt', 'grand_bkash_ref_amt'), ('total_nagad_refund_amt', 'grand_nagad_ref_amt'),
            ('total_upay_refund_amt', 'grand_upay_ref_amt'), ('total_ucash_refund_amt', 'grand_ucash_ref_amt'),
            ('total_check_refund_amt', 'grand_cheque_ref_amt'), ('total_debit_refund_amt', 'grand_debit_card_ref_amt'),
            ('total_credit_refund_amt', 'grand_credit_card_ref_amt'), ('bank_deposit_refund_amt', 'grand_bank_deposit_ref_amt')]
    groups = {'mobile_bank_coll': ['grand_bkash_coll_amt', 'grand_nagad_coll_amt', 'grand_upay_coll_amt', 'grand_ucash_coll_amt'],
              'total_bank_coll_amt': ['grand_cheque_coll_amt', 'grand_debit_card_coll_amt', 'grand_credit_card_coll_amt', 'grand_bank_deposit_coll_amt'],
              'total_mobile_bank_refund': ['grand_bkash_ref_amt', 'grand_nagad_ref_amt', 'grand_upay_ref_amt', 'grand_ucash_ref_amt'],
              'total_bank_refund_amt': ['grand_cheque_ref_amt', 'grand_debit_card_ref_amt', 'grand_credit_card_ref_amt', 'grand_bank_deposit_ref_amt']}
    names = {'grand_bkash_coll_amt': 'Bkash', 'grand_nagad_coll_amt': 'Nagad', 'grand_upay_coll_amt': 'Upay', 'grand_ucash_coll_amt': 'UCash',
             'grand_cheque_coll_amt': 'Cheque', 'grand_debit_card_coll_amt': 'Debit Card', 'grand_credit_card_coll_amt': 'Credit Card',
             'grand_bank_deposit_coll_amt': 'Bank Deposit', 'grand_bkash_ref_amt': 'Bkash', 'grand_nagad_ref_amt': 'Nagad',
             'grand_upay_ref_amt': 'Upay', 'grand_ucash_ref_amt': 'UCash', 'grand_cheque_ref_amt': 'Cheque',
             'grand_debit_card_ref_amt': 'Debit Card', 'grand_credit_card_ref_amt': 'Credit Card', 'grand_bank_deposit_ref_amt': 'Bank Deposit'}
    for inv, c in collections_by_inv_id.items():
        base = {'no': _s(getattr(inv, 'inv_no', None), getattr(inv, 'inv_id', None)),
                'sub': _s(getattr(inv, 'inv_id', None)),   # inv_id, shown under the bill no in the popup
                'date': _d(getattr(inv, 'invoice_date', None)),
                'name': _s(getattr(inv, 'customer_name', None)) + ((' · ' + str(inv.mobile_number)) if getattr(inv, 'mobile_number', None) else '')}
        for src, key in coll:
            _add(out, key, dict(base, note='', mode=names[key], amt=_r(c.get(src))))
        for gkey, parts in groups.items():
            for src, key in coll:
                if key in parts and _r(c.get(src)):
                    _add(out, gkey, dict(base, note='', mode=names[key], amt=_r(c.get(src))))
        # every pay mode this bill was paid / refunded by on these dates (a split bill shows them all)
        used = ['Cash'] if (_r(c.get('total_collection_amt_cash')) or _r(c.get('total_due_collection_amt_cash')) or _r(c.get('total_refund_collection_amt_cash'))) else []
        for src, key in coll:
            if _r(c.get(src)) and names[key] not in used:
                used.append(names[key])
        cash = _r(c.get('total_collection_amt_cash', 0)) + _r(c.get('total_due_collection_amt_cash', 0)) - _r(c.get('total_refund_collection_amt_cash', 0))
        note = []
        if _r(c.get('total_due_collection_amt_cash')):
            note.append('due coll. %s' % _r(c.get('total_due_collection_amt_cash')))
        if _r(c.get('total_refund_collection_amt_cash')):
            note.append('refund %s' % _r(c.get('total_refund_collection_amt_cash')))
        _add(out, 'net_sub_total_coll_cash', dict(base, note=', '.join(note), amt=round(cash, 2),
                                                  mode='Cash' if len(used) <= 1 else 'Mixed (%s)' % ', '.join(used)))

    # ---- collection without invoice ----
    for w in without_inv_coll:
        k = _kind(w.collection_mode)
        key = {'cash': 'grand_woinvcoll_amt', 'mb': 'grand_woinvcoll_mb_amt', 'bank': 'grand_woinvcoll_b_amt'}.get(k)
        if key:
            reg = getattr(w, 'reg_id', None)
            _add(out, key, {'no': _s(w.wo_coll_id), 'date': _d(w.coll_date),
                            'name': _s(getattr(reg, 'full_name', None), getattr(w, 'customer_name', None)),
                            'note': _s(getattr(w, 'descriptions', None), getattr(w, 'bank_name', None)), 'mode': _mname(w.collection_mode),
                            'amt': _r(w.collection_amt)})

    # ---- registration local client / supplier-party payments ----
    for qs, keys, who in ((reg_client_payment, ('grand_regclipay_amt', 'grand_regclipay_mb_amt', 'grand_regclipay_b_amt'), 'reg'),
                          (supplier_client_payment, ('grand_suppclipay_amt', 'grand_suppclipay_mb_amt', 'grand_suppclipay_b_amt'), 'supp')):
        for p in qs:
            k = _kind(p.pay_mode)
            key = {'cash': keys[0], 'mb': keys[1], 'bank': keys[2]}.get(k)
            if not key:
                continue
            if who == 'reg':
                r = getattr(p, 'reg_id', None)
                name = _s(getattr(r, 'full_name', None))
            else:
                r = getattr(p, 'supplier_id', None)
                name = _s(getattr(r, 'supplier_name', None))
            _add(out, key, {'no': _s(p.pay_id), 'date': _d(p.pay_date), 'name': name,
                            'note': _s(getattr(p, 'descriptions', None), getattr(p, 'bank_name', None)), 'mode': _mname(p.pay_mode),
                            'amt': _r(p.pay_amount)})

    # ---- other expense (split by its Pay Mode like the report) ----
    for o in other_rent_exp:
        key = {'cash': 'total_other_exp_amt', 'mb': 'other_exp_mb_amt', 'bank': 'other_exp_b_amt'}.get(mode_kind(getattr(o, 'pay_mode', None)))
        if key:
            lk = getattr(o, 'lookup_id', None)
            _add(out, key, {'no': _s(o.other_exps_id), 'date': _d(o.other_exps_date), 'name': _s(getattr(lk, 'name', None)),
                            'note': _s(getattr(o, 'other_exps_reason', None)), 'mode': _mname(getattr(o, 'pay_mode', None)),
                            'amt': _r(o.other_exps_amt)})

    # ---- carrying / lifting cost ----
    for c in carrying_cost_payment:
        dr = getattr(c, 'driver_id', None)
        _add(out, 'grand_carrying_pay_amt', {'no': _s(c.c_cost_id), 'date': _d(c.c_cost_date), 'name': _s(getattr(dr, 'driver_name', None)),
                                             'note': _s(getattr(c, 'descriptions', None)), 'mode': 'Cash', 'amt': _r(c.c_cost_amt)})

    # ---- salary / loan (by pay mode) ----
    for qs, field, amtf, keys in ((salary_qs, 'payment_mode', 'net_salary', ('salary_cash', 'salary_mobile_banking', 'salary_bank')),
                                  (loan_disb_qs, 'payment_method', 'amount', ('loan_cash', 'loan_mobile_banking', 'loan_bank')),
                                  (loan_repay_qs, 'payment_method', 'amount', ('loan_repay_cash', 'loan_repay_mobile_banking', 'loan_repay_bank'))):
        for s in qs:
            k = _kind(getattr(s, field, ''))
            key = {'cash': keys[0], 'mb': keys[1], 'bank': keys[2]}.get(k)
            if not key:
                continue
            emp = getattr(s, 'emp_id', None) or getattr(s, 'employee', None)
            note = ''
            if hasattr(s, 'month_name'):
                note = '%s %s' % (getattr(s, 'month_name', '') or '', getattr(s, 'salary_year', '') or '')
            _add(out, key, {'no': _s(getattr(s, 'salary_id', None), getattr(s, 'loan_trans_id', None)),
                            'date': _d(getattr(s, 'payment_date', None) or getattr(s, 'transaction_date', None)),
                            'name': _s(emp), 'note': note.strip(), 'mode': _mname(getattr(s, field, '')), 'amt': _r(getattr(s, amtf, 0))})

    # ---- local purchase on cash / its return (same per-line sum the report uses) ----
    for lp in local_purchases:
        amt = 0.0
        for d in local_purchasedtls.filter(lp_id=lp):
            t = (d.lp_rec_qty or 0) * (d.unit_price or 0)
            amt += t - t * ((d.dis_percentage or 0) / 100)
        ret = 0.0
        for rd in lp_returndtls.filter(lp_id=lp):
            rel = local_purchasedtls.model.objects.filter(lp_id=rd.lp_id, item_id=rd.item_id).first()
            if rel:
                t = ((rd.lp_return_qty or 0) - (rd.is_cancel_qty or 0)) * (rel.unit_price or 0)
                ret += t - t * ((rel.dis_percentage or 0) / 100)
        base = {'no': _s(getattr(lp, 'lp_no', None), getattr(lp, 'lp_id', None)), 'date': _d(getattr(lp, 'transaction_date', None)),
                'name': _s(getattr(getattr(lp, 'supplier_id', None), 'supplier_name', None)), 'note': '', 'mode': 'Cash'}
        _add(out, 'grand_total_amt', dict(base, amt=round(amt, 2)))
        _add(out, 'grand_ret_total_amt', dict(base, amt=round(ret, 2)))

    # ---- manual return received ----
    for m in manual_return_rec:
        amt = 0.0
        for d in manu_return_recdtls.filter(manu_ret_rec_id=m):
            t = (d.manu_ret_rec_qty or 0) * (d.unit_price or 0)
            amt += t - t * ((d.dis_percentage or 0) / 100)
        _add(out, 'grand_mrr_total_amt', {'no': _s(getattr(m, 'manu_ret_rec_no', None), getattr(m, 'manu_ret_rec_id', None)),
                                          'date': _d(getattr(m, 'transaction_date', None)), 'name': '', 'note': '', 'mode': 'Cash', 'amt': round(amt, 2)})

    # ---- deposits ----
    for qs, key in ((bank_deposits, 'total_daily_deposit'), (submit_main_branch, 'deposit_main_branch'), (deposit_rec_sub_branch, 'dep_rec_sub_branch')):
        for b in qs:
            bank = getattr(b, 'bank_id', None)
            _add(out, key, {'no': _s(getattr(b, 'statement_id', None), getattr(b, 'pk', None)), 'date': _d(getattr(b, 'deposit_date', None)),
                            'name': _s(getattr(bank, 'bank_name', None), getattr(b, 'bank_name', None)),
                            'note': _s(getattr(b, 'deposit_reason', None), getattr(b, 'descriptions', None), getattr(b, 'remarks', None)),
                            'mode': _s(getattr(b, 'pay_methord', None)) or 'Cash', 'amt': _r(getattr(b, 'deposits_amt', 0))})

    for k in out:
        out[k].sort(key=lambda r: (r['date'], r['no']))
    return out
