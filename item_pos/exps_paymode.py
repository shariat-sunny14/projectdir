"""Pay Mode of an Others Expense (rent_others_exps).

Same pay mode codes the supplier / client payment screens use (clients_transection.PAY_MODE_NAMES,
finance_accounts.posting.PAYMODE_KEY):
    1 Cash, 2 Cheque, 3 Debit Card, 4 Credit Card, 5 Bkash, 6 Nagad, 7 Upay, 8 UCash, 9 Bank Deposit

Kinds used by the reports:
    cash -> 1 (and old rows with no pay mode)  : cash on hand / Day Close / Cash Collection Descriptions
    mb   -> 5, 6, 7, 8                          : Mobile Bank Descriptions
    bank -> 2, 3, 4, 9                          : Bank Descriptions
"""

CASH = '1'
EXPS_PAY_MODES = [
    ('1', 'Cash'),
    ('5', 'Bkash'),
    ('6', 'Nagad'),
    ('7', 'Upay'),
    ('8', 'UCash'),
    ('9', 'Bank Deposit'),
    ('2', 'Cheque'),
    ('3', 'Debit Card'),
    ('4', 'Credit Card'),
]
EXPS_PAY_MODE_NAMES = dict(EXPS_PAY_MODES)
MOBILE_MODES = ('5', '6', '7', '8')
BANK_MODES = ('2', '3', '4', '9')


def norm_mode(v):
    """'1'..'9' as a string; anything empty / unknown is Cash (old rows were all cash)."""
    s = str(v if v is not None else '').strip()
    return s if s in EXPS_PAY_MODE_NAMES else CASH


def mode_kind(v):
    m = norm_mode(v)
    if m in MOBILE_MODES:
        return 'mb'
    if m in BANK_MODES:
        return 'bank'
    return 'cash'


def mode_name(v):
    return EXPS_PAY_MODE_NAMES.get(norm_mode(v), 'Cash')


def is_cash(v):
    return mode_kind(v) == 'cash'


def split_by_kind(rows):
    """rows: rent_others_exps objects. Returns (cash, mobile_bank, bank) amount totals, each rounded to 2 places."""
    cash = mb = bank = 0.0
    for r in rows:
        amt = float(getattr(r, 'other_exps_amt', 0) or 0)
        k = mode_kind(getattr(r, 'pay_mode', None))
        if k == 'mb':
            mb += amt
        elif k == 'bank':
            bank += amt
        else:
            cash += amt
    return round(cash, 2), round(mb, 2), round(bank, 2)
