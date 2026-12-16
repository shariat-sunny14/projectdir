"""Chart of accounts: the system accounts every org gets, and key -> account resolution for the posting rules."""
from django.db import transaction

from .models import GlAccount

A, L, E, I, X = GlAccount.ASSET, GlAccount.LIABILITY, GlAccount.EQUITY, GlAccount.INCOME, GlAccount.EXPENSE

# (code, name, nature, parent code, is_group, system key)
SYSTEM = [
    ('1000', 'Assets', A, None, True, None),
    ('1100', 'Cash & cash equivalents', A, '1000', True, None),
    ('1110', 'Cash in hand (drawer)', A, '1100', False, 'cash'),
    ('1115', 'Cash after Day Close', A, '1100', False, 'cash.afterclose'),   # cash an admin took / paid after the day was closed
    ('1120', 'Cheques in hand', A, '1100', False, 'cheque'),
    ('1130', 'Card settlement receivable', A, '1100', False, 'card'),
    ('1140', 'Mobile wallets', A, '1100', True, None),
    ('1141', 'bKash', A, '1140', False, 'mfs.bkash'),
    ('1142', 'Nagad', A, '1140', False, 'mfs.nagad'),
    ('1143', 'Upay', A, '1140', False, 'mfs.upay'),
    ('1144', 'uCash', A, '1140', False, 'mfs.ucash'),
    ('1149', 'Mobile wallet (not specified)', A, '1140', False, 'mfs.other'),
    ('1150', 'Bank accounts', A, '1100', True, 'bank.group'),
    ('1159', 'Bank (not specified)', A, '1150', False, 'bank.0'),
    ('1160', 'Cash in transit (branch to branch)', A, '1100', False, 'transit'),
    ('1200', 'Accounts receivable (customers)', A, '1000', False, 'ar'),
    ('1300', 'Inventory', A, '1000', False, 'inventory'),
    ('1400', 'Staff loans & advances', A, '1000', False, 'staff'),
    ('1500', 'Fixed assets', A, '1000', True, None),
    ('2000', 'Liabilities', L, None, True, None),
    ('2100', 'Accounts payable (suppliers)', L, '2000', False, 'ap'),
    ('2200', 'Driver / carrying payable', L, '2000', False, 'carrier'),
    ('2300', 'VAT payable', L, '2000', False, 'vat'),
    ('2400', 'Salary deductions payable (tax, PF)', L, '2000', False, 'salary.ded'),
    ('2410', 'Salary payable', L, '2000', False, 'salary.payable'),
    ('3000', 'Equity', E, None, True, None),
    ('3100', "Owner's capital", E, '3000', False, 'capital'),
    ('3200', "Owner's drawings (cash transfer shop to home)", E, '3000', False, 'drawings'),
    ('3900', 'Opening balance equity', E, '3000', False, 'opening'),
    ('4000', 'Income', I, None, True, None),
    ('4100', 'Sales', I, '4000', False, 'sales'),
    ('4110', 'Sales returns', I, '4000', False, 'sales.return'),
    ('4120', 'Sales discounts', I, '4000', False, 'sales.discount'),
    ('4200', 'Other income', I, '4000', True, None),
    ('4210', 'Lifting cost recovered from suppliers', I, '4200', False, 'lifting'),
    ('4220', 'Stock gain (reconciliation)', I, '4200', False, 'stock.gain'),
    ('4230', 'Cash over', I, '4200', False, 'cash.over'),
    ('4240', 'Mobile banking cash out charge', I, '4200', False, 'mfs.charge'),
    ('5000', 'Expenses', X, None, True, None),
    ('5100', 'Cost of goods sold', X, '5000', False, 'cogs'),
    ('5200', 'Carrying & delivery cost', X, '5000', False, 'carrying.exp'),
    ('5300', 'Salary & wages', X, '5000', False, 'salary'),
    ('5400', 'Reward points & bill adjustments', X, '5000', False, 'reward'),
    ('5500', 'Stock loss / damage / expiry', X, '5000', False, 'stock.loss'),
    ('5600', 'Cash short', X, '5000', False, 'cash.short'),
    ('5700', 'Operating expenses', X, '5000', True, 'exp.group'),
    ('5799', 'Other expenses', X, '5700', False, 'exp.other'),
]


@transaction.atomic
def ensure_coa(org_id):
    have = {a.code: a for a in GlAccount.objects.filter(org_id=org_id)}
    keys = set(GlAccount.objects.filter(org_id=org_id).exclude(system_key=None).values_list('system_key', flat=True))
    for code, name, nature, parent, is_group, key in SYSTEM:
        if code in have or (key and key in keys):
            continue
        have[code] = GlAccount.objects.create(org_id=org_id, code=code, name=name, nature=nature, parent=have.get(parent) if parent else None,
                                              is_group=is_group, system_key=key)


def _next_code(org_id, parent):
    """Auto accounts are numbered under their group: 1150-01, 1150-02 ... / 5700-01 ..."""
    n = 1
    while GlAccount.objects.filter(org_id=org_id, code='%s-%02d' % (parent.code, n)).exists():
        n += 1
    return '%s-%02d' % (parent.code, n)


def _dynamic(org_id, key):
    """Accounts made on first use: one per expense type (exp.<lookup id>) and one per bank (bank.<bank id>)."""
    kind, _, ident = key.partition('.')
    if key == 'drawings':   # code 3200 was already used by an own account: make the drawings account under Equity
        parent = GlAccount.objects.filter(org_id=org_id, code='3000').first()
        if parent is None:
            return None
        return GlAccount.objects.create(org_id=org_id, code=_next_code(org_id, parent), name="Owner's drawings (cash transfer shop to home)",
                                        nature=E, parent=parent, system_key=key)
    if key == 'cash.afterclose':   # code 1115 was already used by an own account: make it under Cash & cash equivalents
        parent = GlAccount.objects.filter(org_id=org_id, code='1100').first()
        if parent is None:
            return None
        return GlAccount.objects.create(org_id=org_id, code=_next_code(org_id, parent), name='Cash after Day Close', nature=A, parent=parent, system_key=key)
    if kind == 'exp':
        from user_setup.models import lookup_values
        parent = GlAccount.objects.get(org_id=org_id, system_key='exp.group')
        name = lookup_values.objects.filter(lookup_id=ident).values_list('name', flat=True).first() or ('Expense type %s' % ident)
        nature = X
    elif kind == 'bank':
        from bank_setup.models import bank_lists
        parent = GlAccount.objects.get(org_id=org_id, system_key='bank.group')
        b = bank_lists.objects.filter(bank_id=ident).values('bank_name', 'account_no').first()
        name = ('%s %s' % (b['bank_name'] or '', b['account_no'] or '')).strip() if b else ('Bank %s' % ident)
        nature = A
    else:
        return None
    return GlAccount.objects.create(org_id=org_id, code=_next_code(org_id, parent), name=name[:150], nature=nature, parent=parent, system_key=key)


class Resolver:
    """key -> GlAccount for one org (cached)."""

    def __init__(self, org_id):
        self.org_id = int(org_id)
        ensure_coa(self.org_id)
        self.by_key = {a.system_key: a for a in GlAccount.objects.filter(org_id=self.org_id).exclude(system_key=None)}
        self.by_id = {a.pk: a for a in GlAccount.objects.filter(org_id=self.org_id)}

    def get(self, key):
        if key.startswith('id.'):
            return self.by_id.get(int(key[3:]))
        a = self.by_key.get(key)
        if a is None:
            a = _dynamic(self.org_id, key)
            if a is None:
                a = self.by_key.get('exp.other')
            else:
                self.by_key[key] = a
                self.by_id[a.pk] = a
        return a

    def all(self):
        return sorted(self.by_id.values(), key=lambda a: a.code)
