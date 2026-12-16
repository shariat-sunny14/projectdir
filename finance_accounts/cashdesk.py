"""Daily cash: day open (carry forward + extra cash), cashier sessions, day close (count, difference, lock), review,
bKash / card verification, and the gate that stops billing until the counter is open.

Expected cash is never typed in: it is the drawer's opening cash plus every cash (pay mode 1) posting of the day from
the billing tables (posting.py), so the day close always agrees with the ledger.
"""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db import transaction, IntegrityError
from django.utils import timezone

from .models import AccountSettings, BranchLock, DayBook, CashSession, NonCashCheck
from .posting import postings, money, ZERO, SRC_LABEL, PAYMODE_NAME, pm_int, AFTER_CLOSE_TAG

DENOMINATIONS = [1000, 500, 200, 100, 50, 20, 10, 5, 2, 1]


class RuleError(Exception):
    pass


def today():
    return timezone.localdate()


def settings_for(org_id):
    s, _ = AccountSettings.objects.get_or_create(org_id=int(org_id))
    return s


def enforced(org_id, branch_id=None):
    """Day open / day close is mandatory for every branch: no billing until today is opened and the earlier day is closed."""
    return bool(org_id and branch_id)


def session_required(org_id, branch_id=None):
    """Extra rule a branch can switch on: each cashier must also open their own Cash Session before billing."""
    if not org_id:
        return False
    if branch_id:
        own = BranchLock.objects.filter(branch_id=int(branch_id)).values_list('enforce_cash_session', flat=True).first()
        if own is not None:
            return own
    return AccountSettings.objects.filter(org_id=int(org_id), enforce_cash_session=True).exists()


def branch_locks(org_id, branches):
    """[(branch dict, on?)] for the settings page."""
    return [(b, session_required(org_id, b['branch_id'])) for b in branches]


def set_branch_lock(org_id, branch_id, on, user):
    BranchLock.objects.update_or_create(branch_id=int(branch_id), defaults=dict(org_id=int(org_id), enforce_cash_session=bool(on), updated_by=user))


def _count(counts):
    total, clean = ZERO, {}
    for den in DENOMINATIONS:
        try:
            n = max(0, int((counts or {}).get(str(den), 0) or 0))
        except (TypeError, ValueError):
            raise RuleError('Note counts must be whole numbers')
        clean[str(den)] = n
        total += Decimal(den * n)
    return total, clean


# ------------------------------------------------------------------ day open / close
def legacy_cash_on_hand(org_id, branch_id, upto=None):
    """Old cash-on-hand figure. cash_on_hands is date-wise now (one row per date = that day's net cash), so the balance is
    the SUM of every date row (up to `upto` if given)."""
    from bank_statement.models import cash_on_hands
    return money(cash_on_hands.objects.balance(org_id, branch_id, upto=upto))


def main_cash_point(branch_id):
    """The cash point that takes over the branch's old (branch-wide) cash and the cash entries nobody can be matched to."""
    from .models import CashPoint
    return CashPoint.objects.filter(branch_id=branch_id, is_active=True).order_by('pk').values_list('pk', flat=True).first() or 0


def branch_day(branch_id, d):
    """The Day Close day of the branch on a date. Day Close works for the whole branch (all cash points together); a day
    opened earlier per cash point still counts. An open row comes first."""
    return DayBook.objects.filter(branch_id=branch_id, date=d).order_by('-status', '-id').first() if branch_id else None


def last_closed_day(branch_id, before):
    """The branch's last closed day before a date (the latest close of that date, when it was closed per cash point earlier)."""
    last = DayBook.objects.filter(branch_id=branch_id, status=DayBook.CLOSED, date__lt=before).order_by('-date').values_list('date', flat=True).first()
    if not last:
        return None
    return DayBook.objects.filter(branch_id=branch_id, status=DayBook.CLOSED, date=last).order_by('-closed_on', '-id').first()


def carry_forward(org_id, branch_id, d, cp=0):
    """Cash the branch drawer starts the day with: the counted cash of the branch's last closed day (before any close: the old
    cash-on-hand figure). cp is ignored: Day Close is for the whole branch."""
    last = last_closed_day(branch_id, d)
    if last:
        return last.counted, last
    if DayBook.objects.filter(branch_id=branch_id, date__lt=d).exists():
        return ZERO, None
    return legacy_cash_on_hand(org_id, branch_id), None


def ledger_cash(org_id, branch_id, before):
    """Cash-in-hand balance the ledger holds for the branch before a date (from all the old billing data)."""
    from datetime import timedelta
    return sum((p.amount for p in postings(org_id, branch_id, None, before - timedelta(days=1)) if p.key == 'cash'), ZERO)


def uname(u):
    if not u:
        return ''
    n = ' '.join(x for x in (getattr(u, 'first_name', None), getattr(u, 'last_name', None)) if x and x != 'None')
    return n or u.username


def unclosed_before(branch_id, d, cp=0):
    """The oldest day of the branch before d that was never closed (any cash point; Day Close is for the whole branch)."""
    return DayBook.objects.filter(branch_id=branch_id, status=DayBook.OPEN, date__lt=d).order_by('date').first()


def _check_extra(extra_cash, extra_source, extra_bank_id):
    try:
        extra = money(extra_cash or 0)
    except Exception:
        raise RuleError('Extra cash must be a number')
    if extra < 0:
        raise RuleError('Extra cash cannot be negative')
    if extra > 0 and extra_source not in (DayBook.CAPITAL, DayBook.BANK, DayBook.OTHER):
        raise RuleError('Say where the extra cash came from')
    if extra > 0 and extra_source == DayBook.BANK and not extra_bank_id:
        raise RuleError('Choose the bank the extra cash was withdrawn from')
    return extra


def _first_cash(v):
    try:
        c = money(v)
    except Exception:
        raise RuleError('Cash in the drawer must be a number')
    if c < 0:
        raise RuleError('Cash in the drawer cannot be negative')
    return c


def is_first_day(day):
    """First day of the branch (the only day the drawer cash may be typed in; other cash points use 'extra cash')."""
    return not DayBook.objects.filter(branch_id=day.branch_id).exclude(pk=day.pk).exists()


@transaction.atomic
def edit_opening(user, day, extra_cash=0, extra_source='', extra_bank_id=None, extra_note='', first_cash=None):
    """Fix the opening cash of a day that is still open (extra cash; on the branch's first day also the drawer cash)."""
    day = DayBook.objects.select_for_update().get(pk=day.pk)
    if day.status != DayBook.OPEN:
        raise RuleError('This day is closed. Reopen it first to change the opening cash.')
    if DayBook.objects.filter(branch_id=day.branch_id, date__gt=day.date).exists():
        raise RuleError('A later day is already opened. Only the latest day can be changed.')
    extra = _check_extra(extra_cash, extra_source, extra_bank_id)
    if is_first_day(day) and first_cash not in (None, ''):
        day.carry_forward = _first_cash(first_cash)
        day.opening_adjust = day.carry_forward - ledger_cash(day.org_id, day.branch_id, day.date)
    day.extra_cash = extra
    day.extra_source = extra_source if extra > 0 else ''
    day.extra_bank_id = extra_bank_id if extra > 0 and extra_source == DayBook.BANK else None
    day.extra_note = (extra_note or '').strip()[:250]
    day.opening_cash = day.carry_forward + extra
    day.save()
    return day


@transaction.atomic
def open_day(user, org_id, branch_id, extra_cash=0, extra_source='', extra_bank_id=None, extra_note='', d=None, first_cash=None, cp=0,
             drawer_cash=None, drawer_note=''):
    """drawer_cash: the cash really found in the drawer when it is not what the last close counted (e.g. cash taken out
    after the close). The day then starts with that amount; the difference is kept as an opening adjustment and needs a note."""
    d = d or today()
    cp = 0   # Day Close is for the whole branch
    old = unclosed_before(branch_id, d, cp)
    if old:
        raise RuleError('%s is not closed yet. Close that day first (count the cash and close it), then open today.' % old.date.strftime('%d %b %Y'))
    if DayBook.objects.filter(branch_id=branch_id, date=d).exists():
        raise RuleError('This day is already opened.')
    extra = _check_extra(extra_cash, extra_source, extra_bank_id)
    carry, last = carry_forward(org_id, branch_id, d, cp)
    adjust = ZERO
    if last is None and not DayBook.objects.filter(branch_id=branch_id).exists():
        # first day of the branch: the cash really in the drawer can be typed in
        if first_cash not in (None, ''):
            carry = _first_cash(first_cash)
        adjust = carry - ledger_cash(org_id, branch_id, d)
    elif drawer_cash not in (None, ''):
        real = _first_cash(drawer_cash)
        if real != carry:
            why = (drawer_note or '').strip()
            if len(why) < 5:
                raise RuleError('The drawer has Tk %s but the last close counted Tk %s. Write why (at least 5 characters).' % (real, carry))
            adjust = real - carry
            carry = real
            extra_note = ('Drawer Tk %s (last close Tk %s): %s. %s' % (real, real - adjust, why, (extra_note or '').strip())).strip()
    try:
        return DayBook.objects.create(org_id=org_id, branch_id=branch_id, cash_point_id=cp, date=d, carry_forward=carry, extra_cash=extra,
                                      extra_source=extra_source if extra > 0 else '', extra_bank_id=extra_bank_id if extra > 0 and extra_source == DayBook.BANK else None,
                                      extra_note=(extra_note or '').strip()[:250], opening_cash=carry + extra, opening_adjust=adjust, opened_by=user, opened_on=timezone.now())
    except IntegrityError:
        raise RuleError('This day is already opened.')


def cp_resolver(org_id, branch_id, d1, d2):
    """Which cash point a cash entry belongs to: the one stamped on the entry (bills, payments); else the cash point of the
    entering user's open session at that time; else the user's default cash point; else the main cash point."""
    from .models import CashPointAccess
    main = main_cash_point(branch_id)
    sessions = defaultdict(list)
    for s in CashSession.objects.filter(branch_id=branch_id, date__range=(d1 - timedelta(days=1), d2 + timedelta(days=1)), cash_point_id__isnull=False):
        sessions[s.user_id].append(s)
    default = {}
    for a in CashPointAccess.objects.filter(cash_point__branch_id=branch_id, cash_point__is_active=True).order_by('-is_default', 'cash_point_id'):
        default.setdefault(a.user_id, a.cash_point_id)

    def of(p):
        if p.cp:
            return p.cp
        uid = p.user_id
        if uid:
            ts = p.ts
            if ts is not None and timezone.is_naive(ts):
                ts = timezone.make_aware(ts)
            for s in sessions.get(uid, ()):
                if ts is not None and s.opened_on <= ts <= (s.closed_on or ts):
                    return s.cash_point_id
            if uid in default:
                return default[uid]
        return main
    return of


# How far back a cash session entry may be dated (e.g. a previous day's collection entered in today's session).
SESSION_LOOKBACK_DAYS = 31


def _aware(ts):
    if ts is not None and timezone.is_naive(ts):
        return timezone.make_aware(ts)
    return ts


def cp_rollup(branch_id, d1, d2):
    """Cash point whose Day Close counts an entry. A cash point that does not run its own Day Close on that date (e.g. one set up
    only for the Bank deposit, Salary or Loan form) shares the branch drawer, so its cash entries go into the main cash point's day.
    That keeps Day Close equal to the branch Collection report."""
    main = main_cash_point(branch_id)
    own = set(DayBook.objects.filter(branch_id=branch_id, date__range=(d1, d2), cash_point_id__gt=0).values_list('cash_point_id', 'date'))

    def eff(cpid, d):
        if not cpid:
            return cpid
        cpid = int(cpid)
        return cpid if (cpid, d) in own else main
    return eff


def session_owner(org_id, branch_id, since):
    """Finds the cash session a cash entry belongs to, so Cash Session and Day Close always show the same entries:
    1. the entering user's own session open at that time;
    2. else a session open at that time on the entry's cash point (an entry made without a session, e.g. by the manager,
       goes into the drawer of the cashier working that cash point);
    3. else none: the entry is only in the Day Close of its own date."""
    by_user, by_cp = defaultdict(list), defaultdict(list)
    for s in CashSession.objects.filter(branch_id=branch_id, date__gte=since).order_by('opened_on'):
        by_user[s.user_id].append(s)
        by_cp[s.cash_point_id].append(s)
    now = timezone.now()
    uses_cp = branch_uses_cash_points(branch_id)
    cp_of = cp_resolver(org_id, branch_id, since, timezone.localdate()) if uses_cp else None
    eff = cp_rollup(branch_id, since, timezone.localdate() + timedelta(days=1)) if uses_cp else None

    def inside(s, ts):
        return s.opened_on <= ts <= (s.closed_on or now)

    def of(p):
        if p.ts is None:
            return None
        ts = _aware(p.ts)
        if p.user_id:
            for s in by_user.get(p.user_id, ()):
                if inside(s, ts):
                    return s
        if cp_of:
            cpid = p.cp or cp_of(p)
            if not cpid:
                return None
            hits = [s for s in by_cp.get(int(cpid), ()) if inside(s, ts)]
            if not hits:   # no counter open on that cash point: the counter of the cash point whose day takes its cash
                hits = [s for s in by_cp.get(eff(cpid, timezone.localtime(ts).date()), ()) if inside(s, ts)]
            return hits[0] if hits else None
        hits = [s for s in by_cp.get(None, ()) if inside(s, ts)]
        return hits[0] if len(hits) == 1 else None   # branch without cash points: only when one counter was open
    return of


def _cash_sources():
    """Posting sources that can move cash (sales bills, item cancel, stock and journals never touch the 'cash' key)."""
    from . import posting as P
    return [f for f in P.SOURCES if f not in (P.src_sales, P.src_sales_cancel, P.src_carrying_refund, P.src_stock, P.src_journals)]


def day_cash_lines(org_id, branch_id, d, cp=0):
    """Every cash-drawer movement of the cash point (the whole branch when cp is 0) on the day, from the billing tables (not the day open / close itself).

    An entry made inside a cash session belongs to the day of that session, whatever date was typed on it: a previous day's
    collection entered in today's session is in today's drawer, so it is counted in today's Day Close (and not again on its own date).
    Entries made outside any session belong to their own date."""
    skip = ('DAY_EXTRA', 'DAY_DIFF', 'DAY_OPENADJ')
    since = d - timedelta(days=SESSION_LOOKBACK_DAYS)
    owner = session_owner(org_id, branch_id, since - timedelta(days=1))
    rows = [p for p in postings(org_id, branch_id, d, d + timedelta(days=1)) if p.key == 'cash' and p.src not in skip]
    if CashSession.objects.filter(branch_id=branch_id, date=d).exists():
        rows += [p for p in postings(org_id, branch_id, since, d - timedelta(days=1), sources=_cash_sources()) if p.key == 'cash' and p.src not in skip]
    of = cp_resolver(org_id, branch_id, since, d + timedelta(days=1)) if cp else None
    eff = cp_rollup(branch_id, d, d) if cp else None
    out = []
    for p in rows:
        s = owner(p)
        if s:
            if s.date != d:
                continue
            if cp and eff(p.cp or s.cash_point_id or of(p), d) != cp:
                continue
        else:
            if p.date != d:
                continue
            if cp and eff(of(p), d) != cp:
                continue
        out.append(p)
    out.sort(key=lambda p: (str(p.ts or ''), p.src, p.ref))
    return out


# Day Close > Cash Transfer (Shop to Home): cash the owner takes home from the drawer (not a bank deposit)
HOME_LINE = 'Cash Transfer (Shop to Home)'

# Collection report (Cash Collection Descriptions) lines, in the report's order, with the sign the report shows
REPORT_LINES = ['Net Sub Total Collections (Cash)', 'Other Expense', 'Carrying / Lifting Cost', 'Total Local Purchase On Cash',
                'Total Local Purchase Return On Cash', 'Total Manual Return Recieved', 'Without Invoice Collection (Cash)',
                'Registration Local Client Payment Amount (Cash)', 'Supplier/Party Payment Amount (Cash)', 'Salary Pay Amount (Cash)',
                'Loan Disbursement Amount (Cash)', 'Loan Repayment Amount (Cash)', 'Daily collection received from Sub Branch',
                'Daily collection Deposit from Main Branch', 'Daily Collection Bank Deposit', HOME_LINE]
# salary / loan changed after its day was closed: the change is counted on the day it is made, on its own line (closedday.py)
CORR_LINE = 'Previous Day Salary / Loan Correction'
REPORT_LINES.insert(REPORT_LINES.index('Daily collection received from Sub Branch'), CORR_LINE)
REPORT_SIGN = {k: '(-)' for k in REPORT_LINES}
REPORT_SIGN[CORR_LINE] = '(+/-)'
REPORT_SIGN.update({'Total Local Purchase Return On Cash': '(+)', 'Without Invoice Collection (Cash)': '(+)', 'Loan Repayment Amount (Cash)': '(+)',
                    'Daily collection received from Sub Branch': '(+)', 'Net Sub Total Collections (Cash)': ''})
_SRC_LINE = {'PAY': 'Net Sub Total Collections (Cash)', 'EXPENSE': 'Other Expense', 'CARRY_PAY': 'Carrying / Lifting Cost',
             'LP': 'Total Local Purchase On Cash', 'LP_RETURN': 'Total Local Purchase Return On Cash', 'LP_RETURN_CANCEL': 'Total Local Purchase Return On Cash',
             'MRR': 'Total Manual Return Recieved', 'WOCOLL': 'Without Invoice Collection (Cash)',
             'CLIENT_PAY': 'Registration Local Client Payment Amount (Cash)', 'SUPP_PAY': 'Supplier/Party Payment Amount (Cash)',
             'SALARY': 'Salary Pay Amount (Cash)'}


def report_line(p):
    """The Collection report line a cash entry is shown on."""
    if p.src in ('LOAN', 'SALARY') and (p.narration or '').startswith('[Correction of '):
        return CORR_LINE
    if p.src == 'LOAN':
        return 'Loan Repayment Amount (Cash)' if p.amount > 0 else 'Loan Disbursement Amount (Cash)'
    if p.src == 'HOME':
        return HOME_LINE
    if p.src == 'BANK':
        n = (p.narration or '').lower()
        if 'received from sub branch' in n:
            return 'Daily collection received from Sub Branch'
        if 'sent to main branch' in n:
            return 'Daily collection Deposit from Main Branch'
        return 'Daily Collection Bank Deposit'
    return _SRC_LINE.get(p.src) or SRC_LABEL.get(p.src, p.src)


def home_transfer_total(org_id, branch_id, d1, d2=None):
    """Cash Transfer (Shop to Home) total of a branch in a date range (both ends included). The old billing reports take it
    out of Remaining Collection the same way as a bank / main branch deposit (it is never a bank balance)."""
    from bank_statement.models import daily_bank_statement
    try:
        rows = daily_bank_statement.objects.filter(is_home_transfer=True, org_id=org_id, branch_id=branch_id,
                                                   deposit_date__range=(d1, d2 or d1)).values_list('deposits_amt', flat=True)
        return round(float(sum((float(x or 0) for x in rows), 0.0)), 2)
    except Exception as e:   # a report must never break because of this line
        print('home_transfer_total error:', e)
        return 0.0


def pending_branch_deposits(branch_id, upto=None):
    """(count, total) of sub branch deposits sent to this main branch (up to a date) that it has not received yet."""
    from bank_statement.models import daily_bank_statement
    qs = daily_bank_statement.objects.filter(main_branch_id=branch_id, is_branch_deposit=True, received_ref__isnull=True)
    if upto:
        qs = qs.filter(deposit_date__lte=upto)
    rows = list(qs.values_list('deposits_amt', flat=True))
    return len(rows), sum((money(x) for x in rows), ZERO)


def deposit_status(org_id, branch_id, d):
    """Bank / branch deposits of the day and what is still missing, for the alert at Day Close."""
    from bank_statement.models import daily_bank_statement
    from organizations.models import branchslist
    qs = daily_bank_statement.objects.filter(org_id=org_id, deposit_date=d)
    def tot(q):
        rows = list(q.values_list('deposits_amt', flat=True))
        return len(rows), sum((money(x) for x in rows), ZERO)
    br = branchslist.objects.filter(branch_id=branch_id).values('is_main_branch', 'is_sub_branch').first() or {}
    bank_n, bank_t = tot(qs.filter(branch_id=branch_id, is_bank_statement=True))
    sent_n, sent_t = tot(qs.filter(branch_id=branch_id, is_branch_deposit=True))
    rec_n, rec_t = tot(qs.filter(branch_id=branch_id, is_branch_deposit_receive=True))
    home = list(qs.filter(branch_id=branch_id, is_home_transfer=True).order_by('deposit_id').values('deposit_id', 'deposits_amt', 'deposit_reason', 'ss_created_on'))
    home_n, home_t = len(home), sum((money(x['deposits_amt']) for x in home), ZERO)
    # cash the sub branches sent to this main branch today, against what this branch entered as received
    in_n, in_t = tot(qs.filter(main_branch_id=branch_id, is_branch_deposit=True)) if br.get('is_main_branch') else (0, ZERO)
    missing = []
    pend_n, pend_t = pending_branch_deposits(branch_id, d)
    if pend_n:
        missing.append('%s sub branch deposit(s), Tk %s, are waiting to be received. Receive them in Deposit Received at Sub Branch before Day Close.' % (pend_n, pend_t))
    if br.get('is_main_branch') and in_t > rec_t:
        missing.append('Sub branches sent Tk %s to this branch today, but only Tk %s is entered in Deposit Received at Sub Branch.' % (in_t, rec_t))
    if br.get('is_sub_branch') and not sent_n and not bank_n and not home_n:
        missing.append('No Deposit at Main Branch is entered today.')
    if not br.get('is_sub_branch') and not bank_n and not home_n:
        missing.append('No Bank Statement (bank deposit) is entered today.')
    main = None
    if br.get('is_sub_branch'):
        main = branchslist.objects.filter(org_id=org_id, is_main_branch=True, is_active=True).exclude(branch_id=branch_id).values('branch_id', 'branch_name').first()
    return dict(bank_n=bank_n, bank_t=bank_t, sent_n=sent_n, sent_t=sent_t, rec_n=rec_n, rec_t=rec_t, in_n=in_n, in_t=in_t,
                home_n=home_n, home_t=home_t, home=home,
                is_main=bool(br.get('is_main_branch')), is_sub=bool(br.get('is_sub_branch')), main_branch=main, missing=missing)


def day_summary(day):
    lines = day_cash_lines(day.org_id, day.branch_id, day.date, 0)   # the whole branch: every cash point
    by_src = defaultdict(lambda: [ZERO, ZERO])
    cin = cout = ZERO
    for p in lines:
        if p.amount > 0:
            cin += p.amount
            by_src[p.src][0] += p.amount
        else:
            cout -= p.amount
            by_src[p.src][1] -= p.amount
    # the same lines (names, order and +/-) as Cash Collection Descriptions in the Collection report
    by_line = defaultdict(lambda: [ZERO, ZERO])
    for p in lines:
        b = by_line[report_line(p)]
        if p.amount > 0:
            b[0] += p.amount
        else:
            b[1] -= p.amount
    order = {k: i for i, k in enumerate(REPORT_LINES)}
    groups = [dict(src=k, cin=v[0], cout=v[1], sign=REPORT_SIGN.get(k, '')) for k, v in sorted(by_line.items(), key=lambda x: (order.get(x[0], 99), x[0]))]
    dep_keys = ('Daily collection Deposit from Main Branch', 'Daily Collection Bank Deposit', HOME_LINE)
    deposits = sum((v[1] - v[0] for k, v in by_line.items() if k in dep_keys), ZERO)
    # the same lines, split by the cash session they were entered in, so every session can be matched with the day close
    owner = session_owner(day.org_id, day.branch_id, day.date - timedelta(days=SESSION_LOOKBACK_DAYS + 1))
    qs = CashSession.objects.filter(branch_id=day.branch_id, date=day.date).select_related('user').order_by('opened_on')
    per = {x.pk: dict(s=x, cin=ZERO, cout=ZERO, n=0) for x in qs}
    outside = dict(s=None, cin=ZERO, cout=ZERO, n=0)
    rows = []
    for p in lines:
        x = owner(p)
        b = per.get(x.pk) if x else None
        if x and b is None:   # a session of this day at another cash point whose entry was stamped to this one
            b = per.setdefault(x.pk, dict(s=x, cin=ZERO, cout=ZERO, n=0))
        b = b or outside
        b['n'] += 1
        if p.amount > 0:
            b['cin'] += p.amount
        else:
            b['cout'] -= p.amount
        rows.append(dict(p=p, sno=x.no if x else ''))
    sess = list(per.values())
    for b in sess:
        x = b['s']
        b['net'] = b['cin'] - b['cout']
        b['saved'] = x.status != CashSession.OPEN
        b['same'] = not b['saved'] or (money(x.cash_in) == b['cin'] and money(x.cash_out) == b['cout'])
    outside['net'] = outside['cin'] - outside['cout']
    return dict(lines=lines, rows=rows, groups=groups, cash_in=cin, cash_out=cout, expected=day.opening_cash + cin - cout,
                sessions=sess, outside=outside, deposits=deposits, net_collection=cin - cout + deposits)


def noncash_of_day(org_id, branch_id, d):
    """bKash / card / cheque taken that day, by pay mode (these do not go into the drawer)."""
    out = defaultdict(lambda: ZERO)
    for p in postings(org_id, branch_id, d, d):
        if (p.narration or '').startswith(AFTER_CLOSE_TAG):
            continue   # entries an admin made after Day Close stay out of the day's figures
        if p.src in ('PAY', 'WOCOLL') and p.key not in ('cash', 'ar', 'reward') and p.amount > 0:
            out[p.key] += p.amount
    return dict(out)


AFTER_CLOSE_NO_LIMIT = Decimal('999999999999.00')


def cash_available(org_id, branch_id):
    """Cash in the branch drawer right now: today's open day -> opening + cash in - cash out of the day (the Day Close book);
    no open day -> the cash-on-hand balance. Deposits to the bank / main branch can not be more than this.
    An admin working after Day Close has no drawer limit (the cash does not come out of the counted drawer)."""
    from . import stamp
    if stamp.after_close() is not None:
        return AFTER_CLOSE_NO_LIMIT
    day = branch_day(branch_id, today())
    if day and day.status == DayBook.OPEN:
        return day_summary(day)['expected']
    return legacy_cash_on_hand(org_id, branch_id)


def check_cash_out(org_id, branch_id, amount):
    """Raise RuleError when `amount` is more than the cash the branch has now."""
    have = cash_available(org_id, branch_id)
    if money(amount) > have:
        raise RuleError('Cash on Hands is only Tk %s. You can not deposit / send Tk %s.' % (have, money(amount)))
    return have


def _record_rest_deposit(user, day, amount, rest_to, rest_bank, note=''):
    """Day Close: the cash above what is kept in hand was deposited. Saved as a normal Bank Statement / Deposit at Main Branch row,
    so it shows in those lists and in the Collection report like any other deposit.
    rest_to 'HOME' = Cash Transfer (Shop to Home): saved with is_home_transfer only (no bank), so it is never a bank deposit."""
    from bank_statement.models import daily_bank_statement
    from organizations.models import organizationlst, branchslist
    org = organizationlst.objects.filter(org_id=day.org_id).first()
    br = branchslist.objects.filter(branch_id=day.branch_id).first()
    if not org or not br:
        raise RuleError('Branch not found')
    r = daily_bank_statement(deposits_amt=float(amount), deposit_date=day.date, pay_methord='Cash', org_id=org, branch_id=br,
                             deposit_reason=('Day Close %s: deposited at day close' % day.date.strftime('%d %b %Y'))[:250],
                             ss_creator=user, ss_modifier=user)
    if rest_to == 'HOME':
        r.types_deposit, r.is_home_transfer = HOME_LINE, True
        note = (note or '').strip()
        r.deposit_reason = ('Day Close %s: cash transfer shop to home%s' % (day.date.strftime('%d %b %Y'), (' (%s)' % note) if note else ''))[:250]
    elif rest_to == 'BANK':
        from bank_setup.models import bank_lists
        bank = bank_lists.objects.filter(bank_id=rest_bank, org_id=day.org_id).first() if str(rest_bank or '').isdigit() else None
        if not bank:
            raise RuleError('Choose the bank for the Bank Statement deposit.')
        r.bank_id, r.types_deposit, r.is_bank_statement = bank, 'Day Close Deposit', True
    else:
        main = branchslist.objects.filter(org_id=day.org_id, is_main_branch=True, is_active=True).exclude(branch_id=day.branch_id).first()
        if not main:
            raise RuleError('No main branch is set up to deposit to.')
        r.sub_branch_id, r.main_branch_id, r.types_deposit, r.is_branch_deposit = br, main, 'Deposit at Main Branch', True
    r.cash_point_ref = day.cash_point_id or main_cash_point(day.branch_id) or None
    r.save()
    return r


def _amount(v, what):
    try:
        a = money(v)
    except Exception:
        raise RuleError('%s must be a number' % what)
    if a < 0:
        raise RuleError('%s cannot be negative' % what)
    return a


def _close_open_sessions(user, day):
    """Cash Session and Day Close are one step now: the counters still open on the day are closed with the day. Their cash is
    checked by the one Day Close count, so each is saved at its own book figure and marked checked."""
    now = timezone.now()
    for s in CashSession.objects.select_for_update().filter(branch_id=day.branch_id, date=day.date, status=CashSession.OPEN):
        f = session_figures(s, now)
        s.closed_on, s.cash_in, s.cash_out, s.expected, s.counted, s.difference = now, f['cash_in'], f['cash_out'], f['expected'], f['expected'], ZERO
        s.noncash, s.note, s.status = f['noncash'], 'Closed with Day Close', CashSession.REVIEWED
        s.reviewed_by, s.reviewed_on, s.review_note = user, now, 'Checked in the Day Close count'
        s.save()


@transaction.atomic
def close_day(user, day, counts, note, gross=None, bank_dep=0, bank_id=None, main_dep=0, keep_cash=None, home_dep=0, home_note=''):
    """One-step close (Cash Session + Day Close together).

    1. counts: the notes and coins in the drawer; or gross: the drawer total typed in one figure (used when no note is counted).
    2. bank_dep (to bank bank_id) and main_dep (sub branch only: to the main branch): cash that goes out now. A normal Bank
       Statement / Deposit at Main Branch row is saved for each, so it leaves the book like any other deposit.
       A main branch deposits only to the bank; a sub branch to the bank and / or the main branch.
       home_dep (main and sub branch): Cash Transfer (Shop to Home), cash the owner takes home. It leaves the drawer and the book
       the same way, but is saved as a home transfer (owner's drawings), never as a bank deposit.
    3. Cash on Hand = drawer - deposit; keep_cash (typed by hand) can change it. Cash on Hand is what the next day opens with.
    Difference = Cash on Hand - (book after the deposit). Any difference needs a note."""
    day = DayBook.objects.select_for_update().get(pk=day.pk)
    if day.status != DayBook.OPEN:
        raise RuleError('This day is already closed')
    # sub branch er pathano deposit receive na kore main branch er day close kora jabe na
    pend_n, pend_t = pending_branch_deposits(day.branch_id, day.date)
    if pend_n:
        raise RuleError('সাব ব্রাঞ্চ থেকে পাঠানো %sটি ডিপোজিট (মোট ৳%s) এখনো রিসিভ করা হয়নি। আগে Banking > Deposit Received at '
                        'Sub Branch থেকে রিসিভ করুন, তারপর Day Close করুন।' % (pend_n, pend_t))
    counted, clean = _count(counts)
    if not counted:
        if str(gross or '').strip() == '':
            raise RuleError('Count the notes, or type the total cash in the drawer.')
        counted = _amount(gross, 'Total cash in the drawer')
    bdep = _amount(bank_dep or 0, 'Bank deposit')
    mdep = _amount(main_dep or 0, 'Deposit at Main Branch')
    hdep = _amount(home_dep or 0, 'Cash Transfer (Shop to Home)')
    if mdep > 0:
        from organizations.models import branchslist
        if not branchslist.objects.filter(branch_id=day.branch_id, is_sub_branch=True).exists():
            raise RuleError('Only a sub branch can deposit at the main branch. This branch deposits to the bank.')
    dep = bdep + mdep + hdep
    if dep > counted:
        raise RuleError('Deposit Tk %s is more than the cash in the drawer (Tk %s).' % (dep, counted))
    _close_open_sessions(user, day)
    sm = day_summary(day)
    if dep > 0:
        if bdep > 0:
            _record_rest_deposit(user, day, bdep, 'BANK', bank_id)
        if mdep > 0:
            _record_rest_deposit(user, day, mdep, 'MAIN', None)
        if hdep > 0:
            _record_rest_deposit(user, day, hdep, 'HOME', None, home_note)
        before, sm = sm['expected'], day_summary(day)
        if sm['expected'] != before - dep:   # the deposit must land in this day's book, else nothing is saved
            raise RuleError('The deposit could not be added to this day. Enter it in Bank Statement, then close the day.')
    hand = counted - dep
    if str(keep_cash or '').strip() != '':
        hand = _amount(keep_cash, 'Cash on Hand')
    diff = hand - sm['expected']
    note = (note or '').strip()
    if diff != 0 and len(note) < 5:
        raise RuleError('Cash on Hand Tk %s but the book says Tk %s (difference Tk %s). Write a note (at least 5 characters) to close.' % (hand, sm['expected'], diff))
    clean.update({'_drawer': str(counted), '_deposit': str(dep), '_bank_dep': str(bdep), '_main_dep': str(mdep), '_home_dep': str(hdep), '_hand': str(hand)})
    day.cash_in, day.cash_out, day.expected, day.counted, day.difference = sm['cash_in'], sm['cash_out'], sm['expected'], hand, diff
    day.denominations, day.note, day.status, day.closed_by, day.closed_on = clean, note[:250], DayBook.CLOSED, user, timezone.now()
    day.reviewed_by, day.reviewed_on, day.review_note = None, None, ''   # a (re)closed day waits in Cash Closing Review
    day.save()
    _sync_legacy_cash(day.org_id, day.branch_id, hand, day.date)   # the whole branch drawer, on the closed date
    return day


@transaction.atomic
def delete_home_transfer(user, day, deposit_id):
    """Remove a Cash Transfer (Shop to Home) of an OPEN day (e.g. entered by mistake before the day was reopened).
    The cash goes back into the book of the day; the next Day Close count settles the drawer."""
    from bank_statement.models import daily_bank_statement
    day = DayBook.objects.select_for_update().get(pk=day.pk)
    if day.status != DayBook.OPEN:
        raise RuleError('This day is already closed')
    if not str(deposit_id or '').isdigit():
        raise RuleError('Cash Transfer (Shop to Home) entry not found on this day.')
    r = daily_bank_statement.objects.select_for_update().filter(deposit_id=deposit_id, is_home_transfer=True,
                                                                branch_id=day.branch_id, deposit_date=day.date).first()
    if not r:
        raise RuleError('Cash Transfer (Shop to Home) entry not found on this day.')
    amt = money(r.deposits_amt)
    r.delete()
    return amt


def branch_counted_total(branch_id, counted, day):
    """Counted cash of the whole branch: the latest close of every cash point added together (this close included)."""
    last = {}
    for r in DayBook.objects.filter(branch_id=branch_id, status=DayBook.CLOSED).exclude(pk=day.pk).order_by('date'):
        last[r.cash_point_id] = r.counted
    last[day.cash_point_id] = counted
    return sum(last.values(), ZERO)


def _sync_legacy_cash(org_id, branch_id, amount, d=None):
    """The old cash_on_hands figure becomes the counted cash, so every existing screen shows the real drawer from now on.
    cash_on_hands is date-wise: the closed day's own row is adjusted so that the balance at the end of that day (SUM of every
    row up to it) is exactly the counted cash. Rows of later dates keep their own movements."""
    from django.db.models import F
    from bank_statement.models import cash_on_hands
    from organizations.models import organizationlst, branchslist
    d = d or timezone.localdate()
    diff = round(float(amount) - float(cash_on_hands.objects.balance(org_id, branch_id, upto=d)), 2)
    row = cash_on_hands.objects.select_for_update().filter(org_id=org_id, branch_id=branch_id, cash_date=d).first()
    if row:
        if diff:
            cash_on_hands.objects.filter(pk=row.pk).update(on_hand_cash=F('on_hand_cash') + diff)
    else:
        o = organizationlst.objects.filter(org_id=org_id).first()
        b = branchslist.objects.filter(branch_id=branch_id).first()
        if o and b:
            cash_on_hands.objects.create(org_id=o, branch_id=b, cash_date=d, on_hand_cash=diff)


@transaction.atomic
def reopen_day(user, day, reason):
    day = DayBook.objects.select_for_update().get(pk=day.pk)
    if not (user.is_superuser or getattr(user, 'is_admin', False)):
        raise RuleError('Only an admin can reopen a closed day')
    if day.status != DayBook.CLOSED:
        raise RuleError('This day is not closed')
    if len((reason or '').strip()) < 5:
        raise RuleError('Give a reason (at least 5 characters)')
    if DayBook.objects.filter(branch_id=day.branch_id, date__gt=day.date).exists():
        raise RuleError('A later day is already opened. Only the latest day can be reopened.')
    day.status, day.reopened_by, day.reopened_on, day.reopen_reason = DayBook.OPEN, user, timezone.now(), reason.strip()[:250]
    day.difference = ZERO
    day.reviewed_by, day.reviewed_on, day.review_note = None, None, ''
    day.save()
    return day


# ------------------------------------------------------------------ cashier sessions
def _next_no(branch_id, d):
    prefix = 'CS-%s-' % d.strftime('%Y%m%d')
    n = CashSession.objects.filter(branch_id=branch_id, no__startswith=prefix).count()
    return '%s%02d' % (prefix, n + 1)


def my_open_session(user, branch_id=None):
    qs = CashSession.objects.filter(user=user, status=CashSession.OPEN)
    if branch_id:
        qs = qs.filter(branch_id=branch_id)
    return qs.order_by('-opened_on').first()


def user_cash_points(user, branch_id, form=None):
    """Cash points of the branch the user may use (default first). With form, only the cash points set up for that form.
    Salary / Loan form and an admin (is_admin / superuser): the admin may also use the Salary / Loan cash points of the
    branch without being ticked in Cash Points > Users (see admin_cash_points). The cash gate always asks for the user's
    own branch on these two forms (salary / loan is paid from the payer's branch: payment_branch_id)."""
    from .models import CashPointAccess
    rows = CashPointAccess.objects.filter(user_id=user.pk, cash_point__branch_id=branch_id, cash_point__is_active=True).select_related('cash_point')
    out = [r.cash_point for r in sorted(rows, key=lambda r: (not r.is_default, r.cash_point.name)) if cp_allows(r.cash_point, form)]
    if form in OWN_BRANCH_FORMS and branch_id:
        have = {c.pk for c in out}
        out += [c for c in admin_cash_points(user, form, branch_id) if c.pk not in have]
    return out


# Salary / Loan: the money always goes from the branch of the user who pays (payment_branch_id = user's branch), whatever
# branch the employee works in. The Cash Point picker offers the user's own branch's cash points only (never filtered by
# the employee's branch) and the cash gate checks the user's own branch (middleware.process_view).
OWN_BRANCH_FORMS = ('SALARY', 'LOAN')


def _is_admin(user):
    return bool(user and getattr(user, 'is_authenticated', False) and (getattr(user, 'is_admin', False) or getattr(user, 'is_superuser', False)))


def admin_cash_points(user, form, branch_id):
    """Salary / Loan form, admin only: the active cash points of the branch set up for the form; when none has the form
    ticked, the branch's cash points that work in every form (nothing ticked). [] for everybody else / other forms."""
    if form not in OWN_BRANCH_FORMS or not branch_id or not _is_admin(user):
        return []
    from .models import CashPoint
    cps = list(CashPoint.objects.filter(is_active=True, branch_id=branch_id).order_by('name'))
    ticked = [c for c in cps if form in cp_forms(c)]
    return ticked or [c for c in cps if not cp_forms(c)]


# Forms (screens) a cash point can be set up for. A cash point with none ticked works in every form.
FORMS = [('COLLECTION', 'Collection (billing, due collection, manual return)'), ('PURCHASE', 'Purchase'), ('EXPENSE', 'Expense'), ('GRN', 'GRN'),
         ('PAYMENT', 'Payment (client / supplier)'), ('LOCAL_PURCHASE', 'Local Purchase'), ('BANK', 'Bank deposit'), ('SALARY', 'Salary'), ('LOAN', 'Loan')]
FORM_LABEL = dict(FORMS)


def cp_forms(cp):
    return [x for x in (cp.forms or '').split(',') if x in FORM_LABEL]


def cp_allows(cp, form):
    f = cp_forms(cp)
    return not form or not f or form in f


def cp_store_ids(cp):
    """Store ids a cash point sells from (several can be connected; the old single store_id is the fallback)."""
    ids = list(cp.stores.order_by('-is_default', 'id').values_list('store_id', flat=True))
    return ids or ([cp.store_id] if cp.store_id else [])


def cp_default_store(cp):
    """The store billing selects first for this cash point (the one marked Default, else the first connected)."""
    ids = cp_store_ids(cp)
    return ids[0] if ids else None


def branch_uses_cash_points(branch_id):
    from .models import CashPoint
    return bool(branch_id) and CashPoint.objects.filter(branch_id=branch_id, is_active=True).exists()


def user_cash_point(user, branch_id, cash_point_id=None):
    """The cash point the user works at, checked against the access given. None when the branch does not use cash points yet."""
    if not branch_uses_cash_points(branch_id):
        return None
    mine = user_cash_points(user, branch_id)
    if not mine:
        raise RuleError('No cash point is given to you. Ask the admin: Accounts > Cash Points > Users.')
    if cash_point_id in (None, ''):
        return mine[0]
    cp = next((c for c in mine if str(c.pk) == str(cash_point_id)), None)
    if not cp:
        raise RuleError('You do not have access to that cash point.')
    return cp


def open_session(user, org_id, branch_id, opening_float, counter='', cash_point_id=None):
    d = today()
    cp = user_cash_point(user, branch_id, cash_point_id)
    day = branch_day(branch_id, d)
    if not day:
        raise RuleError("Today's day is not opened yet for this branch. Open the day (opening cash) in Day Close first.")
    if day.status != DayBook.OPEN:
        raise RuleError('Today is already closed for this branch.')
    old = CashSession.objects.filter(user=user, status=CashSession.OPEN).first()
    if old:
        raise RuleError('You already have counter %s open. Close it first.' % old.no)
    fl = money(opening_float)
    if fl < 0:
        raise RuleError('Opening cash cannot be negative')
    if cp:
        counter, cash_point_id = cp.name, cp.pk
    for _ in range(5):
        try:
            with transaction.atomic():
                return CashSession.objects.create(org_id=org_id, branch_id=branch_id, date=d, no=_next_no(branch_id, d), user=user,
                                                  counter=(counter or '').strip()[:60], cash_point_id=cash_point_id, opened_on=timezone.now(), opening_float=fl)
        except IntegrityError:
            continue
    raise RuleError('Could not open the counter, try again')


def auto_open_session(user, org_id, branch_id):
    """Billing without a separate Cash Session step: when the branch needs a counter and today's day is open, the cashier's
    counter is opened by itself at the first sale. The first counter of the day takes the day's opening cash (the whole
    drawer); a later counter starts at 0 (the manager can change it in Cash Session). Day Close does not depend on this."""
    try:
        if not org_id or not branch_id or not enforced(org_id, branch_id) or not session_required(org_id, branch_id):
            return None
        d = today()
        day = branch_day(branch_id, d)
        if not day or day.status != DayBook.OPEN:
            return None
        if CashSession.objects.filter(user=user, status=CashSession.OPEN).exists():
            return None   # already open here, or open at another branch (the gate says which)
        first = not CashSession.objects.filter(branch_id=branch_id, date=d).exists()
        return open_session(user, org_id, branch_id, day.opening_cash if first else ZERO, counter='Auto')
    except RuleError:
        return None


def session_lines(s, until=None, rows=None, owner=None):
    """Cash and non-cash of the session: every entry that belongs to it (see session_owner), the same rule Day Close uses.
    Entries may carry an earlier date than the session (a previous day's collection entered now), so it looks back for them too."""
    end = until or s.closed_on or timezone.now()
    d1 = s.date - timedelta(days=SESSION_LOOKBACK_DAYS)
    if rows is None:
        rows = postings(s.org_id, s.branch_id, d1, timezone.localtime(end).date(), sources=_cash_sources())
    if owner is None:
        owner = session_owner(s.org_id, s.branch_id, d1 - timedelta(days=1))
    out = []
    for p in rows:
        if p.ts is None or p.src in ('DAY_EXTRA', 'DAY_DIFF', 'DAY_OPENADJ', 'JV'):
            continue
        if not (s.opened_on <= _aware(p.ts) <= end):
            continue
        o = owner(p)
        if o is None or o.pk != s.pk:
            continue
        out.append(p)
    out.sort(key=lambda p: (_aware(p.ts), p.src))
    return out


def session_figures(s, until=None, rows=None, owner=None):
    cin = cout = ZERO
    noncash = defaultdict(lambda: ZERO)
    cash_rows = []
    for p in session_lines(s, until, rows, owner):
        if (p.narration or '').startswith(AFTER_CLOSE_TAG):
            continue   # after Day Close: not in any counter
        if p.key == 'cash':
            cash_rows.append(p)
            if p.amount > 0:
                cin += p.amount
            else:
                cout -= p.amount
        elif p.src in ('PAY', 'WOCOLL') and p.key not in ('ar', 'reward') and p.amount > 0:
            noncash[p.key] += p.amount
    return dict(cash_in=cin, cash_out=cout, expected=s.opening_float + cin - cout, noncash={k: str(v) for k, v in noncash.items()}, rows=cash_rows)


def _apply_figures(s, f):
    s.cash_in, s.cash_out, s.expected, s.noncash = f['cash_in'], f['cash_out'], f['expected'], f['noncash']
    s.difference = money(s.counted) - f['expected']


def live_figures(sessions):
    """Closed sessions still waiting for review show the figures worked out now (an entry added, changed or deleted after the
    close shows at once); they are saved when the manager accepts the session. Changes the objects in place, saves nothing."""
    by_branch = defaultdict(list)
    for s in sessions:
        if s.status == CashSession.CLOSED:
            by_branch[(s.org_id, s.branch_id)].append(s)
    for (org_id, branch_id), ss in by_branch.items():
        d1 = min(x.date for x in ss) - timedelta(days=SESSION_LOOKBACK_DAYS)
        d2 = max(timezone.localtime(x.closed_on or timezone.now()).date() for x in ss)
        rows = postings(org_id, branch_id, d1, d2, sources=_cash_sources())
        owner = session_owner(org_id, branch_id, d1 - timedelta(days=1))
        for s in ss:
            _apply_figures(s, session_figures(s, rows=rows, owner=owner))
    return sessions


@transaction.atomic
def close_session(user, s, counts, note):
    s = CashSession.objects.select_for_update().get(pk=s.pk)
    if s.status != CashSession.OPEN:
        raise RuleError('This counter is already closed')
    if s.user_id != user.pk and not (user.is_superuser or getattr(user, 'is_admin', False)):
        raise RuleError('Only the cashier who opened the counter (or an admin) can close it')
    counted, clean = _count(counts)
    now = timezone.now()
    f = session_figures(s, now)
    diff = counted - f['expected']
    note = (note or '').strip()
    if diff != 0 and len(note) < 5:
        raise RuleError('Counted Tk %s but expected Tk %s (difference Tk %s). Write a note (at least 5 characters).' % (counted, f['expected'], diff))
    s.closed_on, s.cash_in, s.cash_out, s.expected, s.counted, s.difference = now, f['cash_in'], f['cash_out'], f['expected'], counted, diff
    s.noncash, s.denominations, s.note, s.status = f['noncash'], clean, note[:250], CashSession.CLOSED
    s.save()
    return s


@transaction.atomic
def review_session(user, s, note=''):
    s = CashSession.objects.select_for_update().get(pk=s.pk)
    if s.status != CashSession.CLOSED:
        raise RuleError('Only a closed counter can be reviewed')
    if s.user_id == user.pk and not _is_admin(user):   # admin (is_admin / superuser) nijer counter o review korte pare
        raise RuleError('যিনি counter close করেছেন তিনি নিজে review করতে পারবেন না। অন্য একজন (manager / admin) review করবেন।')
    _apply_figures(s, session_figures(s))   # save the figures as they are now (the same the review page showed)
    if s.difference != 0 and len((note or '').strip()) < 5:
        raise RuleError('This counter has a difference of Tk %s. Write what was decided (at least 5 characters).' % s.difference)
    s.status, s.reviewed_by, s.reviewed_on, s.review_note = CashSession.REVIEWED, user, timezone.now(), (note or '').strip()[:250]
    s.save()
    return s


def days_waiting_review(org_id=None, branch_id=None):
    """Closed days (Day Close) the manager has not accepted yet."""
    q = DayBook.objects.filter(status=DayBook.CLOSED, reviewed_on__isnull=True)
    if branch_id:
        return q.filter(branch_id=branch_id)
    return q.filter(org_id=org_id) if org_id else q.none()


@transaction.atomic
def review_day(user, day, note=''):
    """Cash Closing Review of a closed day: the manager checks the count, the deposit and the difference and accepts it."""
    day = DayBook.objects.select_for_update().get(pk=day.pk)
    if day.status != DayBook.CLOSED:
        raise RuleError('Only a closed day can be reviewed')
    if day.reviewed_on:
        raise RuleError('This day is already accepted')
    if day.closed_by_id == user.pk and not _is_admin(user):   # admin (is_admin / superuser) nijer Day Close o review korte pare
        raise RuleError('যিনি Day Close করেছেন তিনি নিজে review করতে পারবেন না। অন্য একজন (manager / admin) review করবেন।')
    if day.difference != 0 and len((note or '').strip()) < 5:
        raise RuleError('This day has a difference of Tk %s. Write what was decided (at least 5 characters).' % day.difference)
    day.reviewed_by, day.reviewed_on, day.review_note = user, timezone.now(), (note or '').strip()[:250]
    day.save(update_fields=['reviewed_by', 'reviewed_on', 'review_note'])
    return day


# ------------------------------------------------------------------ bKash / card / cheque verification
def noncash_rows(org_id, branch_id, d_from, d_to, status=None):
    """Bill payments and collections taken by a non-cash pay mode, with their verification state."""
    from item_pos.models import payment_list, without_invoice_collection
    rows = []
    q = payment_list.objects.filter(inv_id__org_id=org_id, pay_date__range=(d_from, d_to), collection_mode__in=['1', '2']).exclude(pay_mode__in=['1', '', None])
    if branch_id:
        q = q.filter(inv_id__branch_id=branch_id)
    for r in q.values('pay_id', 'pay_date', 'pay_mode', 'pay_amt', 'cashout_charge', 'pay_mob_number', 'pay_reference', 'card_info', 'bank_name', 'inv_id', 'inv_id__inv_no', 'inv_id__customer_name',
                      'ss_creator__username', 'inv_id__branch_id', 'ss_created_on'):
        rows.append(dict(src=NonCashCheck.SRC_PAYMENT, id=r['pay_id'], date=r['pay_date'], mode=PAYMODE_NAME.get(pm_int(r['pay_mode']), r['pay_mode']), amount=money(r['pay_amt']) + money(r['cashout_charge']),
                         ref=' '.join(x for x in (r['pay_mob_number'], r['pay_reference'], r['card_info'], r['bank_name']) if x), doc='Bill %s' % (r['inv_id__inv_no'] or r['inv_id']),
                         who=r['inv_id__customer_name'] or '', by=r['ss_creator__username'] or '', inv=r['inv_id'], branch_id=r['inv_id__branch_id'], created=r['ss_created_on']))
    q = without_invoice_collection.objects.filter(org_id=org_id, coll_date__range=(d_from, d_to)).exclude(collection_mode__in=['1', '', None])
    if branch_id:
        q = q.filter(branch_id=branch_id)
    for r in q.values('wo_coll_id', 'coll_date', 'collection_mode', 'collection_amt', 'mobile_number', 'reference', 'card_info', 'bank_name', 'customer_name',
                      'ss_creator__username', 'branch_id', 'ss_created_on'):
        rows.append(dict(src=NonCashCheck.SRC_WOCOLL, id=r['wo_coll_id'], date=r['coll_date'], mode=PAYMODE_NAME.get(pm_int(r['collection_mode']), r['collection_mode']),
                         amount=money(r['collection_amt']), ref=' '.join(x for x in (r['mobile_number'], r['reference'], r['card_info'], r['bank_name']) if x),
                         doc='Collection %s' % r['wo_coll_id'], who=r['customer_name'] or '', by=r['ss_creator__username'] or '', inv=None, branch_id=r['branch_id'], created=r['ss_created_on']))
    try:   # branch name of every row (the page can show all branches)
        from organizations.models import branchslist
        bname = dict(branchslist.objects.filter(branch_id__in={r['branch_id'] for r in rows if r.get('branch_id')}).values_list('branch_id', 'branch_name'))
    except Exception:
        bname = {}
    for r in rows:
        r['branch'] = bname.get(r.get('branch_id'), '')
    # 'After Day Close': saved after the branch's Day Close of that date (admin's non-cash entry, see afterclose.py)
    closed = {}
    if rows:
        for b, dd, c in DayBook.objects.filter(status=DayBook.CLOSED, branch_id__in={r['branch_id'] for r in rows if r.get('branch_id')},
                                               date__in={r['date'] for r in rows}).values_list('branch_id', 'date', 'closed_on'):
            if c and (closed.get((b, dd)) is None or c > closed[(b, dd)]):
                closed[(b, dd)] = c
    for r in rows:
        c, t = closed.get((r.get('branch_id'), r['date'])), _aware(r.pop('created', None))
        r['after_close'] = bool(c and t and t > c)
    checks = {(c.src, c.src_id): c for c in NonCashCheck.objects.filter(src_id__in=[r['id'] for r in rows])}
    for r in rows:
        c = checks.get((r['src'], r['id']))
        r['status'] = c.status if c else 'PENDING'
        r['note'] = c.note if c else ''
        r['checked_by'] = (c.checked_by.username if c and c.checked_by else '')
    if status:
        rows = [r for r in rows if r['status'] == status]
    rows.sort(key=lambda r: (r['date'], r['id']))
    return rows


@transaction.atomic
def verify(user, keys, status, note=''):
    """keys: ['PAY:123', 'WOC:45']. status VERIFIED / DISPUTED / PENDING (take the tick back)."""
    if status not in (NonCashCheck.VERIFIED, NonCashCheck.DISPUTED, 'PENDING'):
        raise RuleError('Choose verified, disputed or pending')
    if status == NonCashCheck.DISPUTED and len((note or '').strip()) < 5:
        raise RuleError('Say what is wrong (at least 5 characters)')
    n = 0
    for k in keys:
        src, _, sid = str(k).partition(':')
        if src not in (NonCashCheck.SRC_PAYMENT, NonCashCheck.SRC_WOCOLL) or not sid.isdigit():
            continue
        if status == 'PENDING':
            NonCashCheck.objects.filter(src=src, src_id=int(sid)).delete()
        else:
            NonCashCheck.objects.update_or_create(src=src, src_id=int(sid), defaults=dict(status=status, note=(note or '').strip()[:250], checked_by=user))
        n += 1
    if not n:
        raise RuleError('Tick at least one payment')
    return n


# ------------------------------------------------------------------ gate
def cash_point_message(user, branch_id, cash_point_ref, store_id=None):
    """None when the bill may be saved at the cash point it names; else why not. Only checked where the branch uses cash points."""
    if not branch_uses_cash_points(branch_id):
        return None
    mine = user_cash_points(user, branch_id, 'COLLECTION')
    if not mine:
        if user_cash_points(user, branch_id):
            return 'None of your cash points is set up for Collection (billing). Ask the admin: Accounts > Cash Points.'
        return 'No cash point is given to you. Ask the admin: Accounts > Cash Points > Users.'
    if str(cash_point_ref or '').strip() == '':
        return 'Choose your cash point in the billing form.'
    cp = next((c for c in mine if str(c.pk) == str(cash_point_ref)), None)
    if not cp:
        return 'You do not have access to that cash point for Collection.'
    if store_id not in (None, '') and cp_store_ids(cp) and str(store_id) not in [str(x) for x in cp_store_ids(cp)]:
        return 'The store does not match the cash point %s. Reload the billing page.' % cp.name
    sess = CashSession.objects.filter(user=user, branch_id=branch_id, status=CashSession.OPEN).first()
    if sess and sess.cash_point_id and sess.cash_point_id != cp.pk:
        return 'Your open cash session is on %s. Bill from that cash point or close the session first.' % sess.counter
    return None


def staff_cp_branches(user, form=None):
    """{cash point id: branch id} of a staff user who was given cash points of more than one branch; None for everybody else.
    Such a user sees all of them in every Cash Point picker, and the page keeps the picker in step with its Branch field.
    Salary / Loan form: always None (the user's own branch's cash points only; the Branch field there is the employee's)."""
    if form in OWN_BRANCH_FORMS:
        return None
    if not user or not getattr(user, 'is_authenticated', False) or not (user.is_staff or user.is_superuser):
        return None
    from .models import CashPointAccess
    m = dict(CashPointAccess.objects.filter(user_id=user.pk, cash_point__is_active=True).values_list('cash_point_id', 'cash_point__branch_id'))
    return m if len(set(m.values())) > 1 else None


def staff_cash_points(user, form=None):
    """Every cash point (of every branch) a multi-branch staff user may use for the form, labelled with the branch name.
    The label is only on the objects in memory (nothing is saved)."""
    from .models import CashPointAccess
    from organizations.models import branchslist
    rows = list(CashPointAccess.objects.filter(user_id=user.pk, cash_point__is_active=True).select_related('cash_point'))
    bn = dict(branchslist.objects.filter(branch_id__in={r.cash_point.branch_id for r in rows}).values_list('branch_id', 'branch_name'))
    home = getattr(user, 'branch_id', None)
    rows.sort(key=lambda r: (r.cash_point.branch_id != home, bn.get(r.cash_point.branch_id, ''), not r.is_default, r.cash_point.name))
    out = []
    for r in rows:
        if cp_allows(r.cash_point, form):
            c = r.cash_point
            c.name = '%s: %s' % (bn.get(c.branch_id) or c.branch_id, c.name)
            out.append(c)
    return out


def cp_field_ctx(request, form, branch_id=None):
    """Template context for the Cash Point field of a form / modal: the cash points the user may use for this form."""
    user = request.user
    branch_id = branch_id or getattr(user, 'branch_id', None)
    try:
        if staff_cp_branches(user, form):   # multi-branch staff: every branch's cash points; the page shows the selected branch's
            cps = staff_cash_points(user, form)
            chosen = request.COOKIES.get('fa_cp', '')
            if cps and not any(str(c.pk) == chosen for c in cps):
                chosen = str(cps[0].pk)
            return dict(fa_cash_points=cps, fa_cp_chosen=chosen)
        cps = user_cash_points(user, branch_id, form) if branch_uses_cash_points(branch_id) else []
    except Exception:
        cps = []
    chosen = request.COOKIES.get('fa_cp', '')
    if cps and not any(str(c.pk) == chosen for c in cps):
        chosen = str(gate_cp(user, branch_id, None, form) or cps[0].pk)
    return dict(fa_cash_points=cps, fa_cp_chosen=chosen)


def form_message(user, branch_id, form):
    """For the money forms other than billing: when the user has cash points but none is set up for this form, say so (None otherwise)."""
    if not form or not branch_uses_cash_points(branch_id):
        return None
    if user_cash_points(user, branch_id) and not user_cash_points(user, branch_id, form):
        return 'None of your cash points is set up for %s. Ask the admin: Accounts > Cash Points.' % FORM_LABEL.get(form, form).split(' (')[0]
    return None


def gate_cp(user, branch_id, cash_point_id=None, form=None):
    """Cash point id the user's entry belongs to: the one named, else the open session's, else the default one. 0 when the branch has none."""
    if not branch_uses_cash_points(branch_id):
        return 0
    if cash_point_id not in (None, ''):
        try:
            return int(cash_point_id)
        except (TypeError, ValueError):
            return 0
    mine = user_cash_points(user, branch_id, form)
    sess = CashSession.objects.filter(user=user, branch_id=branch_id, status=CashSession.OPEN).exclude(cash_point_id__isnull=True).first()
    if sess and (not form or any(c.pk == sess.cash_point_id for c in mine)):
        return sess.cash_point_id
    return mine[0].pk if mine else 0


def gate_message(user, org_id, branch_id, kind, cash_point_id=None, form=None):
    """None when the action may go ahead, else the reason. kind: 'sale' (needs an open counter) or 'cash' (back office)."""
    if not org_id or not branch_id or not enforced(org_id, branch_id):
        return None
    d = today()
    cpn = ''   # Day Close is for the whole branch, whatever cash point the entry is made at
    old = unclosed_before(branch_id, d)
    if old:
        return 'Cash of %s is not closed. Close that day in Accounts > Day Close first.' % old.date.strftime('%d %b %Y')
    day = branch_day(branch_id, d)
    if kind == 'sale':
        if not day:
            return "Today's day is not opened%s. Open it with the opening cash in Accounts > Day Close." % cpn
        if day.status != DayBook.OPEN:
            return 'Today is already closed%s. No more billing today.' % cpn
        if session_required(org_id, branch_id) and not CashSession.objects.filter(user=user, branch_id=branch_id, date=d, status=CashSession.OPEN).exists():
            return 'Open your cash counter first (Accounts > Cash Session).'
    else:
        if day and day.status != DayBook.OPEN:
            return 'Today is already closed%s. Reopen the day to enter more money.' % cpn
    return None


def flow_status(user, org_id, branch_id, cp=0):
    d = today()
    day = branch_day(branch_id, d)
    sess = CashSession.objects.filter(branch_id=branch_id) if branch_id else CashSession.objects.none()
    return dict(today=d, day=day, old=unclosed_before(branch_id, d, cp) if branch_id else None, my=my_open_session(user, branch_id),
                open_n=sess.filter(status=CashSession.OPEN).count(),
                review_n=sess.filter(status=CashSession.CLOSED).count() + (days_waiting_review(branch_id=branch_id).count() if branch_id else 0),
                enforced=enforced(org_id, branch_id), session_required=session_required(org_id, branch_id))
