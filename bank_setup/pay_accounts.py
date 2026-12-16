"""Billing Pay Mode -> the account the money is collected into (Banks Setup).

Pay Mode codes (same as everywhere else in the app):
    1 Cash, 2 Cheque, 3 Debit Card, 4 Credit Card, 5 Bkash, 6 Nagad, 7 Upay, 8 UCash, 9 Bank Deposit

    bank   -> 2, 3, 4, 9 : a bank account from Banks Setup (bank_lists)
    mobile -> 5, 6, 7, 8 : a mobile banking account of the same provider (mobile_bank_accounts)
    cash   -> 1          : no account
"""
from django.db.models import Q

from .models import bank_lists, mobile_bank_accounts

BANK_MODES = ('2', '3', '4', '9')
MOBILE_MODES = ('5', '6', '7', '8')


def _mode(pay_mode):
    return str(pay_mode if pay_mode is not None else '').strip()


def mode_kind(pay_mode):
    m = _mode(pay_mode)
    if m in BANK_MODES:
        return 'bank'
    if m in MOBILE_MODES:
        return 'mobile'
    return 'cash'


def bank_label(b):
    return ('%s (%s)' % (b.bank_name or '', b.account_no or '')).strip() if b.account_no else (b.bank_name or '')


def _mobile_qs(org_id, branch_id=None, pay_mode=None):
    qs = mobile_bank_accounts.objects.filter(org_id=org_id, is_active=True)
    if branch_id:
        qs = qs.filter(Q(branch_id__isnull=True) | Q(branch_id=branch_id))
    if pay_mode:
        qs = qs.filter(provider=_mode(pay_mode))
    return qs


def accounts_for(org_id, pay_mode, branch_id=None):
    """[{'id', 'label'}] the billing Bank Name dropdown shows for this pay mode."""
    if not org_id:
        return []
    kind = mode_kind(pay_mode)
    if kind == 'bank':
        return [{'id': b.bank_id, 'label': bank_label(b)}
                for b in bank_lists.objects.filter(org_id=org_id, is_active=True).order_by('bank_name')]
    if kind == 'mobile':
        return [{'id': m.mb_id, 'label': m.label}
                for m in _mobile_qs(org_id, branch_id, pay_mode).order_by('account_name')]
    return []


def resolve_pay_account(org_id, branch_id, pay_mode, account_id, required=True):
    """Check the account picked on the bill. Returns (bank or None, mobile account or None, label for bank_name).

    Raises ValueError (the bill is rolled back and the message shown) when the account does not belong to the
    org / pay mode, or when none was picked although the pay mode has accounts set up (required=True).
    A pay mode with no account set up keeps working the old way (nothing to pick)."""
    kind = mode_kind(pay_mode)
    acc = str(account_id if account_id is not None else '').strip()
    if kind == 'cash':
        return None, None, None
    if not acc:
        if required and accounts_for(org_id, pay_mode, branch_id):
            what = 'Bank Account' if kind == 'bank' else 'Mobile Banking Account'
            raise ValueError('Please select the %s in "Bank Name" for this pay mode.' % what)
        return None, None, None
    if not acc.isdigit():
        raise ValueError('Invalid account selected in "Bank Name".')
    if kind == 'bank':
        b = bank_lists.objects.filter(bank_id=int(acc), org_id=org_id).first()
        if b is None:
            raise ValueError('Selected bank account was not found for this organization.')
        return b, None, bank_label(b)[:50]
    m = _mobile_qs(org_id, branch_id).filter(mb_id=int(acc)).first()
    if m is None:
        raise ValueError('Selected mobile banking account was not found for this organization / branch.')
    if str(m.provider) != _mode(pay_mode):
        raise ValueError('Selected mobile banking account is not a %s account.' % dict(zip(MOBILE_MODES, ('Bkash', 'Nagad', 'Upay', 'UCash'))).get(_mode(pay_mode), ''))
    return None, m, m.label[:50]


PAY_MODE_NAMES = {'2': 'Cheque', '3': 'Debit Card', '4': 'Credit Card', '5': 'Bkash', '6': 'Nagad', '7': 'Upay', '8': 'UCash', '9': 'Bank Deposit'}


def account_wise_collection(org_id, branch_id, d_from, d_to):
    """Billing collections per account (Accounts > Reports > Account-wise Collection).

    Collection + Due Collection + cash out charge add, Refund takes away. Payments with no account (old bills, or a pay
    mode with no account set up) are shown as "Others" under Bank or Mobile Banking.
    Returns (rows, totals); amounts are Decimal."""
    from decimal import Decimal
    from django.db.models import Sum, Count
    from item_pos.models import payment_list

    def dec(v):
        return Decimal(str(v or 0)).quantize(Decimal('0.01'))

    qs = payment_list.objects.filter(inv_id__org_id=org_id, pay_date__gte=d_from, pay_date__lte=d_to,
                                     collection_mode__in=['1', '2', '3'], pay_mode__in=list(PAY_MODE_NAMES))
    if branch_id:
        qs = qs.filter(inv_id__branch_id=branch_id)

    rows_in = list(qs.values('pay_mode', 'collection_mode', 'bank_id', 'mb_account_id').annotate(amt=Sum('pay_amt'), chg=Sum('cashout_charge'), n=Count('pay_id')))
    # Without Invoice Collection (collection_mode = pay mode, collection_type 3 = refund)
    try:
        from item_pos.models import without_invoice_collection
        wq = without_invoice_collection.objects.filter(org_id=org_id, coll_date__gte=d_from, coll_date__lte=d_to,
                                                       collection_mode__in=list(PAY_MODE_NAMES))
        if branch_id:
            wq = wq.filter(branch_id=branch_id)
        for r in wq.values('collection_mode', 'collection_type', 'bank_id', 'mb_account_id').annotate(amt=Sum('collection_amt'), n=Count('wo_coll_id')):
            rows_in.append(dict(pay_mode=r['collection_mode'], collection_mode='3' if str(r['collection_type']).strip() == '3' else '1',
                                bank_id=r['bank_id'], mb_account_id=r['mb_account_id'], amt=r['amt'], chg=0, n=r['n']))
    except Exception as e:
        print('account_wise_collection without invoice error:', e)

    acc = {}
    for r in rows_in:
        mode = str(r['pay_mode']).strip()
        if r['bank_id']:
            key = ('bank', r['bank_id'])
        elif r['mb_account_id']:
            key = ('mobile', r['mb_account_id'])
        else:
            key = ('bank' if mode in BANK_MODES else 'mobile', 0)   # Others
        row = acc.setdefault(key, dict(collection=Decimal('0'), refund=Decimal('0'), charge=Decimal('0'), count=0, modes=set()))
        if str(r['collection_mode']).strip() == '3':
            row['refund'] += dec(r['amt'])
        else:
            row['collection'] += dec(r['amt'])
            row['charge'] += dec(r['chg'])
        row['count'] += r['n']
        row['modes'].add(PAY_MODE_NAMES.get(mode, mode))

    banks = {b.bank_id: b for b in bank_lists.objects.filter(bank_id__in=[k[1] for k in acc if k[0] == 'bank' and k[1]])}
    mobiles = {m.mb_id: m for m in mobile_bank_accounts.objects.filter(mb_id__in=[k[1] for k in acc if k[0] == 'mobile' and k[1]])}
    rows = []
    for (kind, ident), v in acc.items():
        if not ident:
            name = 'Others'
        elif kind == 'bank':
            name = bank_label(banks[ident]) if ident in banks else 'Bank %s' % ident
        else:
            name = mobiles[ident].label if ident in mobiles else 'Mobile account %s' % ident
        rows.append(dict(key=(kind, ident), kind='Bank' if kind == 'bank' else 'Mobile Banking', account=name, others=not ident,
                         pay_modes=', '.join(sorted(v['modes'])), count=v['count'], collection=v['collection'],
                         charge=v['charge'], refund=v['refund'], net=v['collection'] + v['charge'] - v['refund']))
    rows.sort(key=lambda x: (0 if x['kind'] == 'Bank' else 1, x['others'], x['account'].lower()))
    tot = dict(count=sum(r['count'] for r in rows))
    for k in ('collection', 'charge', 'refund', 'net'):
        tot[k] = sum((r[k] for r in rows), Decimal('0'))
    for kind in ('Bank', 'Mobile Banking'):
        tot[kind] = sum((r['net'] for r in rows if r['kind'] == kind), Decimal('0'))
    return rows, tot


PAYMENT_COLS = (('supplier', 'Supplier'), ('regclient', 'Reg. Client'), ('expense', 'Expense'), ('salary', 'Salary'),
                ('loan_out', 'Loan Given'), ('loan_in', 'Loan Repaid'))


def _account_names(keys):
    banks = {b.bank_id: b for b in bank_lists.objects.filter(bank_id__in=[k[1] for k in keys if k[0] == 'bank' and k[1]])}
    mobiles = {m.mb_id: m for m in mobile_bank_accounts.objects.filter(mb_id__in=[k[1] for k in keys if k[0] == 'mobile' and k[1]])}
    out = {}
    for kind, ident in keys:
        if not ident:
            out[(kind, ident)] = 'Others'
        elif kind == 'bank':
            out[(kind, ident)] = bank_label(banks[ident]) if ident in banks else 'Bank %s' % ident
        else:
            out[(kind, ident)] = mobiles[ident].label if ident in mobiles else 'Mobile account %s' % ident
    return out


def account_wise_payments(org_id, branch_id, d_from, d_to):
    """Money paid OUT of each bank / mobile banking account (and Loan Repaid, money back in), same period / branch rules
    as account_wise_collection:
      Supplier payment, Reg. client payment (paymentsdtls, pay type 6), Other expense / carrying cost (not canceled),
      Salary (net salary, paying branch), Loan given / repaid (paying branch).
    Entries with no account are "Others". Returns (rows, totals); amounts are Decimal.
    out = supplier + reg. client + expense + salary + loan given (Loan Repaid is shown on its own: it is money in)."""
    from decimal import Decimal
    from django.db.models import Sum, Count

    def dec(v):
        return Decimal(str(v or 0)).quantize(Decimal('0.01'))

    modes = list(PAY_MODE_NAMES)
    src = []   # (col, pay_mode, bank_id, mb_id, amount, n)

    def add(col, qs, mode_f, amt_f, id_f):
        for r in qs.values(mode_f, 'bank_id', 'mb_account_id').annotate(a=Sum(amt_f), n=Count(id_f)):
            src.append((col, _mode(r[mode_f]), r['bank_id'], r['mb_account_id'], r['a'], r['n']))

    try:
        from clients_transection.models import paymentsdtls
        q = paymentsdtls.objects.filter(org_id=org_id, pay_date__gte=d_from, pay_date__lte=d_to, pay_type='6', pay_mode__in=modes)
        if branch_id:
            q = q.filter(branch_id=branch_id)
        add('supplier', q.filter(is_supplier_party=True), 'pay_mode', 'pay_amount', 'pay_id')
        add('regclient', q.filter(is_reg_client=True, is_supplier_party=False), 'pay_mode', 'pay_amount', 'pay_id')
    except Exception as e:
        print('account_wise_payments (client / supplier) error:', e)
    try:
        from item_pos.models import rent_others_exps
        q = rent_others_exps.objects.filter(org_id=org_id, other_exps_date__gte=d_from, other_exps_date__lte=d_to,
                                            is_canceled=False, pay_mode__in=modes)
        if branch_id:
            q = q.filter(branch_id=branch_id)
        add('expense', q, 'pay_mode', 'other_exps_amt', 'other_exps_id')
    except Exception as e:
        print('account_wise_payments (expense) error:', e)
    try:
        from hrm.models import employeesalary
        q = employeesalary.objects.filter(org_id=org_id, payment_date__gte=d_from, payment_date__lte=d_to, is_active=True,
                                          payment_mode__in=[int(m) for m in modes])
        if branch_id:
            q = q.filter(payment_branch_id=branch_id)
        add('salary', q, 'payment_mode', 'net_salary', 'salary_id')
    except Exception as e:
        print('account_wise_payments (salary) error:', e)
    try:
        from loan_management.models import LoanTransaction
        q = LoanTransaction.objects.filter(org_id=org_id, transaction_date__gte=d_from, transaction_date__lte=d_to, is_active=True,
                                           payment_method__in=[int(m) for m in modes])
        if branch_id:
            q = q.filter(payment_branch_id=branch_id)
        add('loan_out', q.filter(loan_type=1), 'payment_method', 'amount', 'loan_trans_id')
        add('loan_in', q.filter(loan_type=2), 'payment_method', 'amount', 'loan_trans_id')
    except Exception as e:
        print('account_wise_payments (loan) error:', e)

    acc = {}
    for col, mode, bank, mb, amt, n in src:
        if bank:
            key = ('bank', bank)
        elif mb:
            key = ('mobile', mb)
        else:
            key = ('bank' if mode in BANK_MODES else 'mobile', 0)   # Others
        row = acc.setdefault(key, dict({c: Decimal('0') for c, _ in PAYMENT_COLS}, count=0, modes=set()))
        row[col] += dec(amt)
        row['count'] += n or 0
        row['modes'].add(PAY_MODE_NAMES.get(mode, mode))

    names = _account_names(list(acc))
    rows = []
    for key, v in acc.items():
        out = v['supplier'] + v['regclient'] + v['expense'] + v['salary'] + v['loan_out']
        rows.append(dict(v, key=key, kind='Bank' if key[0] == 'bank' else 'Mobile Banking', account=names[key], others=not key[1],
                         pay_modes=', '.join(sorted(v['modes'])), out=out))
    rows.sort(key=lambda x: (0 if x['kind'] == 'Bank' else 1, x['others'], x['account'].lower()))
    tot = dict(count=sum(r['count'] for r in rows))
    for k in [c for c, _ in PAYMENT_COLS] + ['out']:
        tot[k] = sum((r[k] for r in rows), Decimal('0'))
    return rows, tot


def account_balance_rows(coll_rows, pay_rows):
    """One line per account: In (collection net + loan repaid), Out (payments), Net = In - Out."""
    from decimal import Decimal
    acc = {}
    for r in coll_rows:
        a = acc.setdefault(r['key'], dict(kind=r['kind'], account=r['account'], others=r['others'], cin=Decimal('0'), cout=Decimal('0')))
        a['cin'] += r['net']
    for r in pay_rows:
        a = acc.setdefault(r['key'], dict(kind=r['kind'], account=r['account'], others=r['others'], cin=Decimal('0'), cout=Decimal('0')))
        a['cin'] += r['loan_in']
        a['cout'] += r['out']
    rows = sorted(acc.values(), key=lambda x: (0 if x['kind'] == 'Bank' else 1, x['others'], x['account'].lower()))
    for r in rows:
        r['net'] = r['cin'] - r['cout']
    tot = dict(cin=sum((r['cin'] for r in rows), Decimal('0')), cout=sum((r['cout'] for r in rows), Decimal('0')))
    tot['net'] = tot['cin'] - tot['cout']
    return rows, tot


def user_org_branch(user, fallback_org=None, fallback_branch=None):
    """(org_id, branch_id) of the logged-in user; the given fallback only when the user has none (e.g. superuser)."""
    def _id(v):
        v = getattr(v, 'pk', v)
        return int(v) if str(v or '').isdigit() and str(v) != '0' else None
    org = _id(getattr(user, 'org_id', None))
    branch = _id(getattr(user, 'branch_id', None))
    if org is None:
        org, branch = _id(fallback_org), (branch or _id(fallback_branch))
    return org, branch
