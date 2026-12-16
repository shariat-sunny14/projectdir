from datetime import date, datetime, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils import timezone

from . import cashdesk as CD
from . import hub as H
from . import reports as R
from .coa import ensure_coa, Resolver
from django.db.models import Q
from .models import CashPointStore, CashPoint, CashPointAccess, AccountSettings, GlAccount, JournalVoucher, JournalLine, DayBook, CashSession, NonCashCheck
from .posting import money, ZERO, PAYMODE_NAME, SRC_LABEL

KEY_NAME = {'cash': 'Cash', 'cheque': 'Cheque', 'card': 'Card', 'mfs.bkash': 'bKash', 'mfs.nagad': 'Nagad', 'mfs.upay': 'Upay', 'mfs.ucash': 'uCash', 'bank.0': 'Bank Deposit'}

# page header text: (title, one-line explanation, boxicon)
PAGES = {
    'session': ('Cash Session', 'Your counter for the shift. Open it with the cash you start with, take bills all day, then count the notes and close it. '
                'A manager then checks it in Cash Closing Review.', 'bx-wallet'),
    'review': ('Cash Closing Review', 'For the manager. Every counter with what should have been in the drawer, what was counted and the difference. '
               'Open a closed counter, look at it and accept it.', 'bx-clipboard'),
    'noncash': ('bKash / Card Verification', 'Payments taken by bKash, Nagad, card or cheque. Match each one with the statement or SMS and mark it '
                'Verified, or Disputed when something is wrong.', 'bx-credit-card'),
    'day': ('Cash Session & Day Close', 'One page for the whole day. Morning: open the day with the Cash on Hand (+ any extra cash). '
            'Evening: count the drawer, see the difference with the book, deposit what goes to the bank / main branch; the rest is the '
            'Cash on Hand the next day opens with.', 'bx-lock-alt'),
    'reports': ('Account Reports', 'Every report is made from the bills, collections, purchases, expenses, bank deposits, salary and loans already '
                'entered in the software. Pick a report on the left.', 'bx-bar-chart-alt-2'),
    'jv': ('Journal Voucher', 'For the accountant: an adjustment that no other screen can enter (for example owner\'s capital or a correction).', 'bx-book-add'),
    'coa': ('Chart of Accounts', 'The list of accounts the reports use. The software creates and fills them by itself; add one only when needed.', 'bx-sitemap'),
    'cashpoints': ('Cash Points', 'A cash point is a billing counter. It keeps its cash in one branch (for Day Close), can sell from any store '
                   'of the organization, and only the users you give it to can use it.', 'bx-store-alt'),
    'settings': ('Accounts Settings', 'Daily cash open / close is required for every branch. Here you can also ask each cashier to open their own counter.', 'bx-cog'),
}
CASH_PAGES = ('session', 'review', 'noncash', 'day')


# ------------------------------------------------------------------ page access (User Setup > Access)
# every Accounts page is a feature in the menu tables (menu.py); a user may open it only when it is given to them
PAGE_LINK = {
    'day_close': ('/accounts/day-close/', 'Day Close'), 'cash_session': ('/accounts/cash-session/', 'Cash Session'),
    'cash_review': ('/accounts/cash-review/', 'Cash Closing Review'), 'noncash': ('/accounts/noncash-verify/', 'bKash / Card Verification'),
    'coa': ('/accounts/chart-of-accounts/', 'Chart of Accounts'), 'journals': ('/accounts/journals/', 'Journal Voucher'),
    'report': ('/accounts/reports/', 'Account Reports'), 'acct_settings': ('/accounts/settings/', 'Accounts Settings'),
    'cash_points': ('/accounts/cash-points/', 'Cash Points'),
}


def has_page(user, link):
    if not user or not user.is_authenticated:
        return False
    # superusers too: the Accounts pages follow User Setup > Access for every user
    from user_setup.models import access_list
    return access_list.objects.filter(user_id=user, feature_id__feature_page_link=link, feature_id__is_active=True, is_active=True).exists()


def has_any_page(user, links):
    return any(has_page(user, l) for l in links)


# pages that now open as part of another page (Cash Session is inside Day Close): a user given either one may open it
PAGE_ALSO = {'day_close': ('/accounts/cash-session/',)}


def need_page(key):
    """Refuse an Accounts page to a user who was not given it in User Setup > Access (the page is shown, not a redirect,
    so a billing page that sends the user here can not loop)."""
    link, name = PAGE_LINK[key]

    def deco(view):
        from functools import wraps

        @wraps(view)
        def inner(request, *a, **kw):
            if has_any_page(request.user, (link,) + PAGE_ALSO.get(key, ())):
                return view(request, *a, **kw)
            return render(request, 'finance_accounts/no_access.html', {'page_name': name}, status=403)
        return inner
    return deco


# ------------------------------------------------------------------ helpers
def _parse(s, default=None):
    if not s:
        return default
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y'):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            continue
    return default


def _scope(request, need_branch=False, cp=False, staff_all=False):
    """org / branch the page works on. Superusers can pick any; others are fixed to their own org (and branch when set).
    staff_all: a staff user may pick any branch of the organization or "All branches", and starts on All branches."""
    from organizations.models import organizationlst, branchslist
    u = request.user
    allow_all = bool(staff_all and (u.is_staff or u.is_superuser))
    if allow_all:
        need_branch = False
    src = request.POST if request.method == 'POST' else request.GET
    if u.is_superuser:
        orgs = list(organizationlst.objects.filter(is_active=True).values('org_id', 'org_name'))
        org_id = int(src.get('org') or u.org_id or (orgs[0]['org_id'] if orgs else 0) or 0)
    else:
        org_id = int(u.org_id or 0)
        orgs = list(organizationlst.objects.filter(org_id=org_id).values('org_id', 'org_name'))
    branches = list(branchslist.objects.filter(org_id=org_id, is_active=True).values('branch_id', 'branch_name'))
    raw = src.get('branch')
    if raw is None and allow_all:
        branch_id = None   # staff: every branch
    elif raw is None:
        branch_id = int(u.branch_id) if u.branch_id else (branches[0]['branch_id'] if (need_branch and branches) else None)
    else:
        branch_id = int(raw) if str(raw).isdigit() else None
    if need_branch and not branch_id and branches:
        branch_id = branches[0]['branch_id']
    bname = next((b['branch_name'] for b in branches if b['branch_id'] == branch_id), 'All branches')
    can_pick = u.is_superuser or not u.branch_id or allow_all
    sc = dict(org_id=org_id, branch_id=branch_id, orgs=orgs, branches=branches, branch_name=bname, can_pick=can_pick, need_branch=need_branch,
              cps=[], cp=0, cp_name='', uses_cp=False, cp_blocked=False)
    if cp:
        _cp_scope(request, sc, src)
    return sc


def _cp_scope(request, sc, src):
    """The cash point the page works on. A branch without cash points works branch-wide (cp 0). Admins can pick any cash point of
    the branch; other users only theirs (their open session's, else their default)."""
    u, branch = request.user, sc['branch_id']
    if not branch or not CD.branch_uses_cash_points(branch):
        return
    sc['uses_cp'] = True
    if u.is_superuser or getattr(u, 'is_admin', False):
        cps = list(CashPoint.objects.filter(branch_id=branch, is_active=True).order_by('name'))
    else:
        cps = CD.user_cash_points(u, branch)
    sc['cps'] = cps
    if not cps:
        sc['cp_blocked'] = True
        return
    ids = {c.pk for c in cps}
    raw = src.get('cp')
    if raw and str(raw).isdigit() and int(raw) in ids:
        cp = int(raw)
    else:
        mine = CD.my_open_session(u, branch)
        mine_default = CD.user_cash_points(u, branch)
        cp = mine.cash_point_id if mine and mine.cash_point_id in ids else (mine_default[0].pk if mine_default and mine_default[0].pk in ids else cps[0].pk)
    sc['cp'] = cp
    sc['cp_name'] = next(c.name for c in cps if c.pk == cp)


def steps(user, org_id, branch_id, cp=0):
    """The four cash-counter steps with the tag that says what is waiting."""
    today = CD.today()
    st = CD.flow_status(user, org_id, branch_id, cp)
    pending_nc = len(CD.noncash_rows(org_id, branch_id, today - timedelta(days=30), today, 'PENDING')) if org_id else 0
    day, old = st['day'], st['old']
    if not branch_id and org_id:   # All branches (staff): count every branch of the organization
        st['review_n'] = (CashSession.objects.filter(org_id=org_id, status=CashSession.CLOSED).count()
                          + CD.days_waiting_review(org_id=org_id).count())
    if not branch_id:
        dtag, dstate = 'Pick a branch', 'info'
    elif old:
        dtag, dstate = '%s not closed' % old.date.strftime('%d %b'), 'bad'
    elif not day:
        dtag, dstate = 'Not opened yet', 'warn'
    elif day.status == DayBook.OPEN:
        dtag, dstate = 'Open, not closed yet', 'info'
    else:
        dtag, dstate = 'Closed', 'ok'
    return [
        dict(key='day', n=1, title='Cash Session & Day Close', who='Open the day with Cash on Hand; at night count, deposit and close.', url='fa_day_close',
             tag=dtag, state=dstate),
        dict(key='review', n=2, title='Cash Closing Review', who='Manager: check each closed counter and accept it.', url='fa_cash_review',
             tag=('%d waiting' % st['review_n']) if st['review_n'] else 'Nothing to review', state='warn' if st['review_n'] else 'ok'),
        dict(key='noncash', n=3, title='bKash / Card Verification', who='Manager: match bKash, card and cheque payments with the statement.', url='fa_noncash',
             tag=('%d waiting' % pending_nc) if pending_nc else 'All checked', state='warn' if pending_nc else 'ok'),
    ]


def _alerts_bust(sc):
    """Billing form / bell / side menu counts of Cash Closing Review and bKash / Card Verification: refresh now."""
    try:
        from .alerts import bust
        bust(sc['org_id'], sc['branch_id'])
    except Exception:
        pass


def _ctx(request, sc, active, **kw):
    title, about, icon = PAGES.get(active, ('Accounts', '', 'bx-calculator'))
    kw.update(next_url=_next(request), sc=sc, active=active, page_title=title, page_about=about, page_icon=icon,
              status=CD.flow_status(request.user, sc['org_id'], sc['branch_id'], sc['cp']) if sc['org_id'] else None,
              denoms=CD.DENOMINATIONS, is_admin=request.user.is_superuser or getattr(request.user, 'is_admin', False))
    if active in CASH_PAGES and sc['org_id']:
        kw['steps'] = steps(request.user, sc['org_id'], sc['branch_id'], sc['cp'])
    return kw


def _next(request):
    """The billing page the user was sent from (only a local path)."""
    n = request.POST.get('next') or request.GET.get('next') or ''
    return n if n and url_has_allowed_host_and_scheme(n, allowed_hosts={request.get_host()}) and n.startswith('/') else ''


def _back(request, name, sc, extra=''):
    url = reverse(name) + '?org=%s&branch=%s%s%s' % (sc['org_id'], sc['branch_id'] or '', ('&cp=%s' % sc['cp']) if sc.get('cp') else '', extra)
    n = _next(request)
    if n:
        url += '&' + urlencode({'next': n})
    return redirect(url)


def _resume(request, sc):
    """After a day / counter is opened: go back to the billing page if nothing else blocks it, else to the next step."""
    n = _next(request)
    if not n:
        return None
    CD.auto_open_session(request.user, sc['org_id'], sc['branch_id'])   # no separate Cash Session step
    msg = CD.gate_message(request.user, sc['org_id'], sc['branch_id'], 'sale', sc['cp'] or None)
    if not msg:
        return redirect(n)
    return None


def _counts(post):
    return {str(d): post.get('n_%d' % d, 0) for d in CD.DENOMINATIONS}


def _drawers(user, branch_id):
    """Cash points the user may work at (Accounts > Cash Points), default first."""
    try:
        return CD.user_cash_points(user, branch_id)
    except Exception:
        return []


# ------------------------------------------------------------------ home
@login_required()
def home(request):
    sc = _scope(request, need_branch=True)
    return _back(request, 'fa_day_close', sc)


# ------------------------------------------------------------------ day close
def _posted_day(request, sc):
    """The day a Day Close form was posted for. The page can show an older day of the branch-wide drawer (cash point 0) or of
    another cash point than the one picked now, so the day is found by its id within the branch, then access is checked."""
    raw = str(request.POST.get('day') or '')
    day = DayBook.objects.filter(pk=int(raw), branch_id=sc['branch_id']).first() if raw.isdigit() else None
    if not day:
        raise CD.RuleError('This day was not found. Reload the page and try again.')
    return day


def _bn_close_error(msg):
    """Day Close er error Bangla te (ajax toastr er jonno). (text, field) return kore."""
    import re
    m = re.match(r'Cash on Hand Tk (\S+) but the book says Tk (\S+) \(difference Tk (\S+)\)', msg)
    if m:
        return ('Cash on Hand ৳%s কিন্তু হিসাবে আছে ৳%s (পার্থক্য ৳%s)। কারণ লিখে Note দিন (কমপক্ষে ৫ অক্ষর)।' % m.groups(), 'note')
    m = re.match(r'Deposit Tk (\S+) is more than the cash in the drawer \(Tk (\S+)\)', msg)
    if m:
        return ('ডিপোজিট ৳%s ড্রয়ারের টাকার (৳%s) চেয়ে বেশি।' % m.groups(), '')
    m = re.match(r'(.+) must be a number$', msg)
    if m:
        return ('%s সংখ্যায় লিখুন।' % m.group(1), '')
    m = re.match(r'(.+) cannot be negative$', msg)
    if m:
        return ('%s মাইনাস হতে পারবে না।' % m.group(1), '')
    fixed = {
        'This day is already closed': 'এই দিন আগেই Day Close হয়ে গেছে।',
        'Count the notes, or type the total cash in the drawer.': 'নোটগুলো গুনে লিখুন, অথবা ড্রয়ারের মোট টাকা লিখুন।',
        'Only a sub branch can deposit at the main branch. This branch deposits to the bank.': 'শুধু সাব ব্রাঞ্চ মেইন ব্রাঞ্চে ডিপোজিট দিতে পারে। এই ব্রাঞ্চ ব্যাংকে ডিপোজিট দেবে।',
        'The deposit could not be added to this day. Enter it in Bank Statement, then close the day.': 'ডিপোজিট এই দিনের হিসাবে যোগ করা যায়নি। Bank Statement এ এন্ট্রি দিয়ে তারপর Day Close করুন।',
        'Choose the bank for the Bank Statement deposit.': 'Bank Statement ডিপোজিটের জন্য ব্যাংক বেছে নিন।',
        'This day was not found. Reload the page and try again.': 'দিনটি পাওয়া যায়নি। পেজ রিলোড করে আবার চেষ্টা করুন।',
        'Note counts must be whole numbers': 'নোটের সংখ্যা পূর্ণ সংখ্যা হতে হবে।',
    }
    return (fixed.get(msg, msg), '')


@login_required()
@need_page('day_close')
def day_close(request):
    sc = _scope(request, need_branch=True)   # Day Close is for the whole branch (all cash points together)
    org_id, branch_id, cp = sc['org_id'], sc['branch_id'], sc['cp']
    if request.method == 'POST' and branch_id and sc['cp_blocked']:
        messages.error(request, 'No cash point is given to you. Ask the admin: Accounts > Cash Points > Users.')
        return _back(request, 'fa_day_close', sc)
    ajax = request.method == 'POST' and request.headers.get('x-requested-with') == 'XMLHttpRequest' and request.POST.get('action') == 'close'
    if ajax and branch_id and sc['cp_blocked']:
        from django.http import JsonResponse
        return JsonResponse({'ok': False, 'error': 'আপনাকে কোনো Cash Point দেওয়া হয়নি। Admin কে বলুন: Accounts > Cash Points > Users।'})
    if request.method == 'POST' and branch_id:
        act = request.POST.get('action')
        try:
            if act == 'open':
                d = CD.open_day(request.user, org_id, branch_id, request.POST.get('extra_cash') or 0, request.POST.get('extra_source', ''),
                                int(request.POST['extra_bank']) if (request.POST.get('extra_bank') or '').isdigit() else None, request.POST.get('extra_note', ''),
                                first_cash=request.POST.get('first_cash'), cp=cp,
                                drawer_cash=request.POST.get('drawer_cash') if request.POST.get('drawer_diff') else None,
                                drawer_note=request.POST.get('drawer_note', ''))
                messages.success(request, 'Day opened with opening cash Tk %s. Billing can start now.' % d.opening_cash)
                r = _resume(request, sc)
                if r:
                    return r
            elif act == 'edit_open':
                day = _posted_day(request, sc)
                d = CD.edit_opening(request.user, day, request.POST.get('extra_cash') or 0, request.POST.get('extra_source', ''),
                                    int(request.POST['extra_bank']) if (request.POST.get('extra_bank') or '').isdigit() else None, request.POST.get('extra_note', ''),
                                    first_cash=request.POST.get('first_cash'))
                messages.success(request, 'Opening cash changed to Tk %s.' % d.opening_cash)
            elif act == 'close':
                day = _posted_day(request, sc)
                use_notes = request.POST.get('count_mode', 'notes') == 'notes'
                d = CD.close_day(request.user, day, _counts(request.POST) if use_notes else {}, request.POST.get('note', ''),
                                 gross=request.POST.get('gross') if not use_notes else None,
                                 bank_dep=request.POST.get('bank_dep') or 0, bank_id=request.POST.get('deposit_bank'),
                                 main_dep=request.POST.get('main_dep') or 0,
                                 home_dep=request.POST.get('home_dep') or 0, home_note=request.POST.get('home_note', ''),
                                 keep_cash=request.POST.get('keep_cash') if request.POST.get('hand_manual') else None)
                dep = (d.denominations or {}).get('_deposit') or '0'
                home = (d.denominations or {}).get('_home_dep') or '0'
                dep_out = Decimal(dep) - Decimal(home)   # bank / main branch part only
                messages.success(request, '%s is closed and locked.%s%s Cash on Hand Tk %s carries to the next day.' % (
                    d.date.strftime('%d %b %Y'), (' Tk %s deposited.' % dep_out) if dep_out else '',
                    (' Tk %s transferred shop to home.' % home) if Decimal(home) else '', d.counted))
                if d.date < CD.today() and not CD.branch_day(branch_id, CD.today()):
                    messages.info(request, 'Now open today (%s) with the opening cash. Billing opens right after.' % CD.today().strftime('%d %b %Y'))
                if ajax:
                    from django.http import JsonResponse
                    return JsonResponse({'ok': True, 'message': '%s Day Close হয়েছে।' % d.date.strftime('%d %b %Y'),
                                         'redirect': _back(request, 'fa_day_close', sc).url})
            elif act == 'del_home':
                day = _posted_day(request, sc)
                amt = CD.delete_home_transfer(request.user, day, request.POST.get('home_id'))
                messages.success(request, 'Cash Transfer (Shop to Home) Tk %s removed. It is back in the book of the day.' % amt)
            elif act == 'reopen':
                day = _posted_day(request, sc)
                CD.reopen_day(request.user, day, request.POST.get('reason', ''))
                messages.success(request, '%s is open again.' % day.date.strftime('%d %b %Y'))
        except CD.RuleError as e:
            if ajax:   # Day Close: page reload na, toastr e Bangla error
                from django.http import JsonResponse
                txt, field = _bn_close_error(str(e))
                return JsonResponse({'ok': False, 'error': txt, 'field': field})
            messages.error(request, str(e))
        return _back(request, 'fa_day_close', sc)
    today = CD.today()
    pick = _parse(request.GET.get('day'))
    old = CD.unclosed_before(branch_id, today, cp) if branch_id else None
    if pick and branch_id:
        day = CD.branch_day(branch_id, pick)
    else:
        day = old or CD.branch_day(branch_id, today)
    shown = day.date if day else (pick or today)
    summary = CD.day_summary(day) if day and day.status == DayBook.OPEN else None
    carry, last = CD.carry_forward(org_id, branch_id, today, cp) if branch_id else (ZERO, None)
    sessions = list(CashSession.objects.filter(branch_id=branch_id, date=day.date).select_related('user')) if day else []
    open_s = [s for s in sessions if s.status == CashSession.OPEN]
    wait_s = [s for s in sessions if s.status == CashSession.CLOSED]
    nc_wait = len(CD.noncash_rows(org_id, branch_id, day.date, day.date, 'PENDING')) if day else 0
    # Day Close count starts from what the cashiers already counted at their session close (no need to count twice)
    prefill, from_s, rest = None, [], ZERO
    dep = CD.deposit_status(org_id, branch_id, day.date) if day and day.status == DayBook.OPEN else None
    done_s = [s for s in sessions if s.status != CashSession.OPEN]
    if day and day.status == DayBook.OPEN and done_s and not open_s:
        tot = {d: 0 for d in CD.DENOMINATIONS}
        for s in done_s:
            for k, v in (s.denominations or {}).items():
                try:
                    tot[int(k)] = tot.get(int(k), 0) + max(0, int(v or 0))
                except (TypeError, ValueError):
                    continue
        prefill = [(d, tot.get(d, 0)) for d in CD.DENOMINATIONS]
        from_s = done_s
        CD.live_figures(done_s)
        if summary:
            rest = summary['expected'] - sum((s.expected for s in done_s), ZERO)
    from bank_setup.models import bank_lists
    banks = bank_lists.objects.filter(org_id=org_id).values('bank_id', 'bank_name', 'account_no')
    history, seen = [], set()
    for h in (DayBook.objects.filter(branch_id=branch_id).select_related('closed_by').order_by('-date', '-status', '-id')[:62] if branch_id else []):
        if h.date not in seen and len(history) < 31:   # one row per day (a day closed per cash point earlier shows once)
            seen.add(h.date)
            history.append(h)
    latest_closed = DayBook.objects.filter(branch_id=branch_id).order_by('-date', '-id').first() if branch_id else None
    return render(request, 'finance_accounts/day_close.html', _ctx(request, sc, 'day', day=day, shown=shown, summary=summary, carry=carry, last=last,
                                                                    sessions=sessions, open_s=open_s, wait_s=wait_s, nc_wait=nc_wait, banks=banks, prefill=prefill, from_s=from_s, rest=rest, dep=dep,
                                                                    history=history, today=today, old=old, latest=latest_closed,
                                                                    first_day=bool(branch_id) and not DayBook.objects.filter(branch_id=branch_id).exclude(pk=day.pk if day else 0).exists(),
                                                                    src_label=SRC_LABEL))


# ------------------------------------------------------------------ cash session
@login_required()
def cash_session(request):
    """Cash Session is part of the Day Close page now (one page, one flow). Old links and menu entries land there."""
    q = request.GET.urlencode()
    return redirect(reverse('fa_day_close') + ('?' + q if q else ''))


@login_required()
@need_page('cash_review')
def cash_review(request):
    sc = _scope(request, need_branch=True, staff_all=True)   # every counter of the branch (staff: or every branch)
    branch_id = sc['branch_id']
    org_id = sc['org_id']
    at = {'branch_id': branch_id} if branch_id else {'org_id': org_id}
    today = CD.today()
    src = request.POST if request.method == 'POST' else request.GET
    d_from, d_to = _parse(src.get('from'), today - timedelta(days=14)), _parse(src.get('to'), today)
    cashier, tab = src.get('cashier', ''), src.get('tab', 'waiting')
    if request.method == 'POST':
        try:
            if request.POST.get('day'):
                dy = get_object_or_404(DayBook, pk=request.POST.get('day'), **at)
                CD.review_day(request.user, dy, request.POST.get('note', ''))
                messages.success(request, 'Day Close of %s accepted.' % dy.date.strftime('%d %b %Y'))
            else:
                s = get_object_or_404(CashSession, pk=request.POST.get('session'), **at)
                CD.review_session(request.user, s, request.POST.get('note', ''))
                messages.success(request, 'Session %s accepted.' % s.no)
            _alerts_bust(sc)
        except CD.RuleError as e:
            messages.error(request, str(e))
        return _back(request, 'fa_cash_review', sc, '&from=%s&to=%s&cashier=%s&tab=%s' % (d_from, d_to, cashier, tab))
    base = CashSession.objects.filter(date__range=(d_from, d_to), **at).select_related('user', 'reviewed_by')
    # closed days (Day Close): a waiting day is always listed, whatever the dates; the others follow the dates
    dbase = DayBook.objects.filter(status=DayBook.CLOSED, **at).filter(
        Q(date__range=(d_from, d_to)) | Q(reviewed_on__isnull=True)).select_related('closed_by', 'reviewed_by')
    cashiers = sorted({(s.user_id, CD.uname(s.user)) for s in base} | {(dd.closed_by_id, CD.uname(dd.closed_by)) for dd in dbase if dd.closed_by_id},
                      key=lambda x: x[1])
    if cashier.isdigit():
        base = base.filter(user_id=int(cashier))
        dbase = dbase.filter(closed_by_id=int(cashier))
    alld = list(dbase.order_by('-date'))
    bmap = {b['branch_id']: b['branch_name'] for b in sc['branches']}
    for dd in alld:
        dd.branch_name = bmap.get(dd.branch_id, '')
        den = dd.denominations or {}
        dd.deposit = Decimal(str(den.get('_deposit') or 0))
        dd.drawer = Decimal(str(den.get('_drawer') or dd.counted or 0))
    dgroups = {'waiting': [dd for dd in alld if not dd.reviewed_on],
               'diff': [dd for dd in alld if dd.difference != 0],
               'reviewed': [dd for dd in alld if dd.reviewed_on],
               'open': [],
               'all': alld}
    allr = CD.live_figures(list(base.order_by('-opened_on')))   # waiting sessions: figures as they are now, saved on Accept
    groups = {'waiting': [s for s in allr if s.status == CashSession.CLOSED],
              'diff': [s for s in allr if s.status != CashSession.OPEN and s.difference != 0],
              'reviewed': [s for s in allr if s.status == CashSession.REVIEWED],
              'open': [s for s in allr if s.status == CashSession.OPEN],
              'all': allr}
    if tab not in groups:
        tab = 'waiting'
    rows = groups[tab]
    days = dgroups[tab]
    for s in rows:
        s.branch_name = bmap.get(s.branch_id, '')
    for s in rows:
        s.noncash_named = {KEY_NAME.get(k, k): Decimal(v) for k, v in (s.noncash or {}).items()}
    tabs = [('waiting', 'Waiting for review'), ('diff', 'With a difference'), ('reviewed', 'Reviewed'), ('open', 'Still open'), ('all', 'All')]
    return render(request, 'finance_accounts/cash_review.html', _ctx(request, sc, 'review', rows=rows, days=days, tab=tab, d_from=d_from, d_to=d_to,
                                                                      cashier=cashier, cashiers=cashiers,
                                                                      tabs=[(k, t, len(groups[k]) + len(dgroups[k])) for k, t in tabs]))


@login_required()
@need_page('noncash')
def noncash(request):
    sc = _scope(request, staff_all=True)   # staff: every branch by default
    today = CD.today()
    src = request.POST if request.method == 'POST' else request.GET
    d_from = _parse(src.get('from'), today - timedelta(days=30))
    d_to = _parse(src.get('to'), today)
    tab = src.get('tab', 'PENDING')
    mode = src.get('mode', '')
    if request.method == 'POST':
        try:
            n = CD.verify(request.user, request.POST.getlist('pick'), request.POST.get('mark'), request.POST.get('note', ''))
            word = {'VERIFIED': 'verified', 'DISPUTED': 'marked disputed', 'PENDING': 'put back to waiting'}.get(request.POST.get('mark'), 'updated')
            messages.success(request, '%d payment(s) %s.' % (n, word))
            _alerts_bust(sc)
        except CD.RuleError as e:
            messages.error(request, str(e))
        return _back(request, 'fa_noncash', sc, '&from=%s&to=%s&tab=%s&mode=%s' % (d_from, d_to, tab, mode))
    allr = CD.noncash_rows(sc['org_id'], sc['branch_id'], d_from, d_to, None)
    modes = sorted({r['mode'] for r in allr})
    if mode:
        allr = [r for r in allr if r['mode'] == mode]
    by = {k: [r for r in allr if r['status'] == k] for k in ('PENDING', 'VERIFIED', 'DISPUTED')}
    tiles = [(k, lbl, len(by[k]), sum((r['amount'] for r in by[k]), ZERO)) for k, lbl in (('PENDING', 'Waiting to be checked'), ('VERIFIED', 'Verified'), ('DISPUTED', 'Disputed'))]
    if tab not in ('PENDING', 'VERIFIED', 'DISPUTED', 'ALL'):
        tab = 'PENDING'
    rows = allr if tab == 'ALL' else by[tab]
    rows = sorted(rows, key=lambda r: (r['date'], r['id']), reverse=True)
    tabs = [('PENDING', 'Waiting', len(by['PENDING'])), ('VERIFIED', 'Verified', len(by['VERIFIED'])), ('DISPUTED', 'Disputed', len(by['DISPUTED'])), ('ALL', 'All', len(allr))]
    return render(request, 'finance_accounts/noncash.html', _ctx(request, sc, 'noncash', rows=rows, tiles=tiles, tabs=tabs, tab=tab, d_from=d_from, d_to=d_to,
                                                                  modes=modes, mode=mode))


# ------------------------------------------------------------------ chart of accounts
@login_required()
@need_page('coa')
def coa(request):
    sc = _scope(request)
    org_id = sc['org_id']
    ensure_coa(org_id)
    if request.method == 'POST':
        act = request.POST.get('action')
        try:
            if act == 'add':
                parent = get_object_or_404(GlAccount, pk=request.POST.get('parent'), org_id=org_id, is_group=True)
                code = (request.POST.get('code') or '').strip()
                name = (request.POST.get('name') or '').strip()
                if not code or not name:
                    raise CD.RuleError('Code and name are required')
                if GlAccount.objects.filter(org_id=org_id, code=code).exists():
                    raise CD.RuleError('Code %s is already used' % code)
                GlAccount.objects.create(org_id=org_id, code=code[:20], name=name[:150], nature=parent.nature, parent=parent,
                                         is_group=request.POST.get('is_group') == '1', note=(request.POST.get('note') or '')[:250])
                messages.success(request, 'Account %s %s added.' % (code, name))
            elif act == 'rename':
                a = get_object_or_404(GlAccount, pk=request.POST.get('acct'), org_id=org_id)
                a.name = (request.POST.get('name') or a.name).strip()[:150]
                a.save(update_fields=['name'])
                messages.success(request, 'Renamed.')
        except CD.RuleError as e:
            messages.error(request, str(e))
        return _back(request, 'fa_coa', sc)
    accts = list(GlAccount.objects.filter(org_id=org_id).order_by('code'))
    by_id = {a.pk: a for a in accts}
    for a in accts:
        a.depth = R._depth(a, by_id)
    return render(request, 'finance_accounts/coa.html', _ctx(request, sc, 'coa', accts=accts, groups=[a for a in accts if a.is_group]))


# ------------------------------------------------------------------ journal vouchers
def _next_jv(org_id, d):
    prefix = 'JV-%d-' % d.year
    last = JournalVoucher.objects.filter(org_id=org_id, no__startswith=prefix).order_by('-no').values_list('no', flat=True).first()
    return '%s%05d' % (prefix, (int(last.rsplit('-', 1)[1]) + 1) if last else 1)


@login_required()
@need_page('journals')
def journals(request):
    sc = _scope(request, need_branch=True)
    org_id, branch_id = sc['org_id'], sc['branch_id']
    ensure_coa(org_id)
    leaves = GlAccount.objects.filter(org_id=org_id, is_group=False, is_active=True).order_by('code')
    if request.method == 'POST':
        act = request.POST.get('action')
        try:
            with transaction.atomic():
                if act == 'save':
                    d = _parse(request.POST.get('date'), CD.today())
                    lines = []
                    for a, dr, cr, nar in zip(request.POST.getlist('acct'), request.POST.getlist('dr'), request.POST.getlist('cr'), request.POST.getlist('lnar')):
                        dr, cr = money(dr), money(cr)
                        if not a or (dr == 0 and cr == 0):
                            continue
                        if dr and cr:
                            raise CD.RuleError('A line can have a debit or a credit, not both')
                        acct = leaves.filter(pk=a).first()
                        if not acct:
                            raise CD.RuleError('Choose an account on every line')
                        lines.append((acct, dr, cr, nar))
                    if len(lines) < 2:
                        raise CD.RuleError('A journal needs at least two lines')
                    tdr, tcr = sum(l[1] for l in lines), sum(l[2] for l in lines)
                    if tdr != tcr:
                        raise CD.RuleError('Debit Tk %s and credit Tk %s do not match' % (tdr, tcr))
                    v = JournalVoucher.objects.create(org_id=org_id, branch_id=branch_id, no=_next_jv(org_id, d), date=d, narration=(request.POST.get('narration') or '')[:300],
                                                      ref_no=(request.POST.get('ref_no') or '')[:60], amount=tdr, created_by=request.user)
                    for i, (acct, dr, cr, nar) in enumerate(lines, 1):
                        JournalLine.objects.create(voucher=v, line_no=i, account=acct, debit=dr, credit=cr, narration=(nar or '')[:250])
                    if request.POST.get('post_now') == '1':
                        v.status, v.posted_by, v.posted_on = JournalVoucher.POSTED, request.user, timezone.now()
                        v.save()
                    messages.success(request, 'Journal %s saved%s.' % (v.no, ' and posted' if v.status == JournalVoucher.POSTED else ' as draft'))
                else:
                    v = get_object_or_404(JournalVoucher, pk=request.POST.get('jv'), org_id=org_id)
                    if act == 'post':
                        if v.status != JournalVoucher.DRAFT:
                            raise CD.RuleError('Only a draft can be posted')
                        v.status, v.posted_by, v.posted_on = JournalVoucher.POSTED, request.user, timezone.now()
                        v.save()
                        messages.success(request, '%s posted.' % v.no)
                    elif act == 'cancel':
                        if v.status != JournalVoucher.DRAFT:
                            raise CD.RuleError('A posted journal cannot be cancelled; reverse it instead')
                        v.status, v.reason = JournalVoucher.CANCELLED, (request.POST.get('reason') or '')[:250]
                        v.save()
                        messages.success(request, '%s cancelled.' % v.no)
                    elif act == 'reverse':
                        if v.status != JournalVoucher.POSTED or hasattr(v, 'reversed_by'):
                            raise CD.RuleError('Only a posted journal that is not reversed yet can be reversed')
                        reason = (request.POST.get('reason') or '').strip()
                        if len(reason) < 5:
                            raise CD.RuleError('Give a reason (at least 5 characters)')
                        d = CD.today()
                        r = JournalVoucher.objects.create(org_id=org_id, branch_id=v.branch_id, no=_next_jv(org_id, d), date=d, status=JournalVoucher.POSTED,
                                                          narration=('Reversal of %s: %s' % (v.no, reason))[:300], amount=v.amount, reversal_of=v, reason=reason[:250],
                                                          created_by=request.user, posted_by=request.user, posted_on=timezone.now())
                        for ln in v.lines.all():
                            JournalLine.objects.create(voucher=r, line_no=ln.line_no, account=ln.account, debit=ln.credit, credit=ln.debit, narration=ln.narration)
                        messages.success(request, '%s reversed by %s.' % (v.no, r.no))
        except CD.RuleError as e:
            messages.error(request, str(e))
        return _back(request, 'fa_journals', sc)
    vouchers = JournalVoucher.objects.filter(org_id=org_id).prefetch_related('lines__account').order_by('-date', '-id')[:100]
    return render(request, 'finance_accounts/journals.html', _ctx(request, sc, 'jv', vouchers=vouchers, leaves=leaves, today=CD.today(), blank=range(4)))


# ------------------------------------------------------------------ reports
def _org_head(org_id):
    from organizations.models import organizationlst
    o = organizationlst.objects.filter(org_id=org_id).first()
    if not o:
        return {}
    logo = ''
    try:
        logo = o.org_logo.url if o.org_logo else ''
    except Exception:
        logo = ''
    phone = ', '.join(x for x in (o.hotline, o.phone) if x)
    return dict(name=o.org_name or '', address=o.address or '', phone=phone, email=o.email or '', logo=logo,
                initials=''.join(w[0] for w in (o.org_name or 'A').replace('.', ' ').split()[:2]).upper())


def _period(request, single=False):
    today = CD.today()
    if single:
        d = _parse(request.GET.get('to') or request.GET.get('date'), today)
        return d, d
    d_from = _parse(request.GET.get('from'), today.replace(day=1))
    d_to = _parse(request.GET.get('to'), today)
    if d_from > d_to:
        d_from, d_to = d_to, d_from
    return d_from, d_to


SINGLE_DATE = ('daily-close', 'balance-sheet', 'customer-dues', 'supplier-dues')


@login_required()
@need_page('report')
def report(request, kind=None):
    kind = H.OLD_SLUG.get(kind, kind) or 'daily-close'
    if kind not in H.REPORT_INFO:
        kind = 'daily-close'
    info = H.REPORT_INFO[kind]
    sc = _scope(request, need_branch=(kind == 'daily-close'))
    org_id, branch_id = sc['org_id'], sc['branch_id']
    single = kind in SINGLE_DATE
    d_from, d_to = _period(request, single)
    ctx = _ctx(request, sc, 'reports', kind=kind, info=info, groups=H.REPORTS, d_from=d_from, d_to=d_to, single=single,
               org=_org_head(org_id), printed_on=timezone.localtime(), printed_by=CD.uname(request.user), ran=bool(request.GET.get('run') or request.GET.get('to')))
    if kind == 'daily-close':
        bk = R.Book(org_id, branch_id, d_to)
        ctx['dc'] = H.daily_close(bk, d_to)
    elif kind == 'cash-book':
        bk = R.Book(org_id, branch_id, d_to)
        acct = bk.res.by_key.get('cash')
        ctx['acct'] = acct
        ctx['opening'], ctx['lines'], ctx['closing'], _ = R.ledger(bk, acct, d_from, d_to)
        ctx['tin'] = sum((l['dr'] for l in ctx['lines']), ZERO)
        ctx['tout'] = sum((l['cr'] for l in ctx['lines']), ZERO)
    elif kind == 'session-variance':
        ctx['sessions'], ctx['days'], ctx['stot'], ctx['dtot'] = H.session_variance(org_id, branch_id, d_from, d_to)
    elif kind == 'noncash':
        rows = CD.noncash_rows(org_id, branch_id, d_from, d_to, request.GET.get('status') or None)
        ctx['rows'], ctx['f_status'] = rows, request.GET.get('status', '')
        bym = {}
        for r in rows:
            m = bym.setdefault(r['mode'], dict(mode=r['mode'], n=0, amount=ZERO, verified=ZERO, waiting=ZERO, disputed=ZERO))
            m['n'] += 1
            m['amount'] += r['amount']
            m[{'VERIFIED': 'verified', 'DISPUTED': 'disputed'}.get(r['status'], 'waiting')] += r['amount']
        ctx['bymode'] = list(bym.values())
        ctx['total'] = sum((r['amount'] for r in rows), ZERO)
    elif kind in ('customer-dues', 'supplier-dues'):
        key = 'ar' if kind == 'customer-dues' else 'ap'
        bk = R.Book(org_id, branch_id, d_to)
        rows, total = R.party_balances(bk, key, d_to)
        sign = 1 if key == 'ar' else -1
        for r in rows:
            r['due'] = r['balance'] * sign
        ctx['prows'] = sorted(rows, key=lambda r: -r['due'])
        ctx['ptotal'] = total * sign
        ctx['owing'] = sum((r['due'] for r in rows if r['due'] > 0), ZERO)
        ctx['advance'] = -sum((r['due'] for r in rows if r['due'] < 0), ZERO)
        ctx['pkey'] = key
    elif kind == 'party-ledger':
        key = request.GET.get('key', 'ar')
        key = key if key in ('ar', 'ap') else 'ar'
        bk = R.Book(org_id, branch_id, d_to)
        plist, _ = R.party_balances(bk, key, d_to)
        for r in plist:
            r['key'] = '%s:%s' % (r['ptype'], r['pid'])
        ctx['plist'] = sorted(plist, key=lambda r: r['name'].lower())
        ctx['pkey'] = key
        pid = request.GET.get('party', '')
        party = None
        if ':' in pid:
            t, i = pid.split(':', 1)
            if i.lstrip('-').isdigit():
                party = (t, int(i))
        ctx['party_val'] = pid
        if party:
            acct = bk.res.by_key.get(key)
            op, lines, cl, _ = R.ledger(bk, acct, d_from, d_to, party)
            ctx['party_name'] = next((r['name'] for r in plist if (r['ptype'], r['pid']) == party), '%s #%s' % party)
            ctx['opening'], ctx['lines'], ctx['closing'] = op, lines, cl
            ctx['party'] = party
    elif kind == 'profit-loss':
        bk = R.Book(org_id, branch_id, d_to, d_from)
        ctx['pl'] = H.profit_loss(bk, d_from, d_to)
        # which items push cost of goods sold up (cost more than sale value): shown under the statement
        ctx['cc_rows'], ctx['cc_lines'], ctx['cc_tot'] = H.cogs_check(org_id, branch_id, d_from, d_to)
    elif kind == 'expenses':
        bk = R.Book(org_id, branch_id, d_to, d_from)
        ctx['heads_all'] = H.expense_accounts(bk)
        ctx['f_head'] = request.GET.get('head', '')
        ctx['erows'], ctx['eheads'], ctx['etotal'] = H.expense_register(bk, d_from, d_to, ctx['f_head'] or None)
    elif kind == 'balance-sheet':
        bk = R.Book(org_id, branch_id, d_to)
        ctx['sections'], ctx['totals'] = R.balance_sheet(bk, d_to)
        t = ctx['totals']
        ctx['diff'] = t.get('ASSET', ZERO) - t.get('LIABILITY', ZERO) - t.get('EQUITY', ZERO)
    elif kind == 'trial-balance':
        bk = R.Book(org_id, branch_id, d_to)
        ctx['rows'], ctx['tot'] = R.trial_balance(bk, d_from, d_to)
    elif kind == 'ledger':
        bk = R.Book(org_id, branch_id, d_to)
        accts = [a for a in bk.accounts()]
        aid = request.GET.get('acct')
        acct = next((a for a in accts if str(a.pk) == aid), None) or bk.res.by_key.get('cash')
        ctx['acct'], ctx['accts'] = acct, accts
        ctx['opening'], ctx['lines'], ctx['closing'], _ = R.ledger(bk, acct, d_from, d_to)
    elif kind == 'day-book':
        bk = R.Book(org_id, branch_id, d_to, d_from)
        ctx['f_ac'] = request.GET.get('ac') if request.GET.get('ac') in ('only', 'hide') else ''
        ctx['docs'] = R.day_book(bk, d_from, d_to, ac=ctx['f_ac'])
    elif kind == 'account-collection':
        from bank_setup.pay_accounts import account_wise_collection, account_wise_payments, account_balance_rows
        ctx['arows'], ctx['atot'] = account_wise_collection(org_id, branch_id, d_from, d_to)
        ctx['prows'], ctx['ptot'] = account_wise_payments(org_id, branch_id, d_from, d_to)
        ctx['brows'], ctx['btot'] = account_balance_rows(ctx['arows'], ctx['prows'])
    elif kind == 'after-close':
        bk = R.Book(org_id, branch_id, d_to, d_from)
        ctx['ac_users'] = R.after_close_journal(bk, d_from, d_to)
    return render(request, 'finance_accounts/report.html', ctx)


# ------------------------------------------------------------------ settings
@login_required()
@need_page('acct_settings')
def acct_settings(request):
    sc = _scope(request)
    if not (request.user.is_superuser or getattr(request.user, 'is_admin', False)):
        return HttpResponseForbidden('Only an admin can change accounts settings')
    if request.method == 'POST':
        changed = []
        for b in sc['branches']:
            v = request.POST.get('lock_%s' % b['branch_id'])
            if v in ('0', '1'):
                CD.set_branch_lock(sc['org_id'], b['branch_id'], v == '1', request.user)
                changed.append('%s %s' % (b['branch_name'], 'ON' if v == '1' else 'OFF'))
        nc = request.POST.get('noncash_after_close')
        if nc in ('0', '1') and sc['org_id']:
            st = CD.settings_for(sc['org_id'])
            if st.noncash_after_close != (nc == '1'):
                st.noncash_after_close, st.updated_by = nc == '1', request.user
                st.save(update_fields=['noncash_after_close', 'updated_by', 'updated_on'])
            changed.append('Non-cash after Day Close %s' % ('ON' if nc == '1' else 'OFF'))
        messages.success(request, 'Saved. %s.' % (', '.join(changed) or 'no change'))
        return _back(request, 'fa_settings', sc)
    nc_on = bool(sc["org_id"]) and AccountSettings.objects.filter(org_id=int(sc['org_id']), noncash_after_close=True).exists()
    return render(request, 'finance_accounts/settings.html', _ctx(request, sc, 'settings', locks=CD.branch_locks(sc['org_id'], sc['branches']), noncash_after_close=nc_on))


def _set_default_store(cp, sids, wanted):
    """The store billing selects first for this cash point (the first ticked store when none is chosen)."""
    try:
        wanted = int(wanted)
    except (TypeError, ValueError):
        wanted = None
    if wanted not in sids:
        wanted = sids[0] if sids else None
    cp.stores.update(is_default=False)
    if wanted is not None:
        cp.stores.filter(store_id=wanted).update(is_default=True)


# ------------------------------------------------------------------ cash points
def _cp_back(request, org_id, extra=None):
    """Back to the Cash Points page, keeping the organization and the in-page filters (branch tab, store)."""
    q = {'org': org_id}
    for k in ('b', 'store'):
        v = request.POST.get('keep_' + k) or ''
        if v:
            q[k] = v
    q.update(extra or {})
    return redirect(reverse('fa_cash_points') + '?' + urlencode(q))


@login_required()
@need_page('cash_points')
def cash_points(request):
    """Cash points of the whole organization. Each cash point still belongs to one branch (its cash is counted in that branch's
    Day Close), but any store of the organization can be connected to it and any user of the organization can be given it."""
    from django.contrib.auth import get_user_model
    sc = _scope(request, need_branch=True)
    org_id = sc['org_id']
    if not (request.user.is_superuser or getattr(request.user, 'is_admin', False)):
        return HttpResponseForbidden('Only an admin can set up cash points.')
    User = get_user_model()
    bname = {b['branch_id']: b['branch_name'] for b in sc['branches']}
    if request.method == 'POST' and org_id:
        act = request.POST.get('action')
        try:
            if act in ('add', 'edit'):
                name = (request.POST.get('name') or '').strip()[:80]
                if len(name) < 2:
                    raise CD.RuleError('Give the cash point a name')
                from store_setup.models import store as _st
                sids = [int(x) for x in request.POST.getlist('store_ids') if x.isdigit()]
                ok_ids = set(_st.objects.filter(store_id__in=sids, org_id=org_id).values_list('store_id', flat=True))
                sids = [x for x in sids if x in ok_ids]
                fkeys = [k for k, _ in CD.FORMS if k in request.POST.getlist('forms')]
                vals = dict(code=(request.POST.get('code') or '').strip()[:20], name=name, store_id=sids[0] if sids else None, forms=','.join(fkeys))
                if act == 'add':
                    raw = request.POST.get('cp_branch') or ''
                    branch_id = int(raw) if raw.isdigit() else None
                    if branch_id not in bname:
                        raise CD.RuleError('Choose the branch whose cash this counter keeps')
                    if CashPoint.objects.filter(branch_id=branch_id, name__iexact=name).exists():
                        raise CD.RuleError('%s already has a cash point named "%s"' % (bname[branch_id], name))
                    with transaction.atomic():
                        newcp = CashPoint.objects.create(org_id=org_id, branch_id=branch_id, created_by=request.user, **vals)
                        CashPointStore.objects.bulk_create([CashPointStore(cash_point=newcp, store_id=x) for x in sids])
                        _set_default_store(newcp, sids, request.POST.get('default_store'))
                    messages.success(request, 'Cash point "%s" added to %s. Now give users access to it.' % (name, bname[branch_id]))
                    return _cp_back(request, org_id, {'open': 'u%s' % newcp.pk})
                cp = get_object_or_404(CashPoint, pk=request.POST.get('cp'), org_id=org_id)
                if CashPoint.objects.filter(branch_id=cp.branch_id, name__iexact=name).exclude(pk=cp.pk).exists():
                    raise CD.RuleError('Another cash point of this branch has that name')
                with transaction.atomic():
                    for k, x in vals.items():
                        setattr(cp, k, x)
                    cp.save()
                    cp.stores.exclude(store_id__in=sids).delete()
                    for x in sids:
                        CashPointStore.objects.get_or_create(cash_point=cp, store_id=x)
                    _set_default_store(cp, sids, request.POST.get('default_store'))
                messages.success(request, '"%s" saved.' % cp.name)
            elif act == 'toggle':
                cp = get_object_or_404(CashPoint, pk=request.POST.get('cp'), org_id=org_id)
                cp.is_active = not cp.is_active
                cp.save(update_fields=['is_active'])
                messages.success(request, '%s is now %s.' % (cp.name, 'active' if cp.is_active else 'switched off'))
            elif act == 'access':
                cp = get_object_or_404(CashPoint, pk=request.POST.get('cp'), org_id=org_id)
                ids = {int(x) for x in request.POST.getlist('users') if x.isdigit()}
                default_ids = {int(x) for x in request.POST.getlist('defaults') if x.isdigit()} & ids
                # only users of the cash point's own branch, or users not fixed to any branch (admins)
                # users of the cash point's own branch, users not fixed to any branch, and staff (they may work at counters of several branches)
                valid = set(User.objects.filter(org_id=org_id, pk__in=ids).filter(Q(branch_id__isnull=True) | Q(branch_id=0) | Q(branch_id=cp.branch_id)
                                                                                   | Q(is_staff=True) | Q(is_superuser=True))
                            .values_list('pk', flat=True))
                refused = len(ids - valid)
                with transaction.atomic():
                    CashPointAccess.objects.filter(cash_point=cp).exclude(user_id__in=valid).delete()
                    for uid in valid:
                        CashPointAccess.objects.update_or_create(cash_point=cp, user_id=uid, defaults=dict(is_default=uid in default_ids))
                        if uid in default_ids:   # one default cash point per user per branch
                            CashPointAccess.objects.filter(user_id=uid, cash_point__branch_id=cp.branch_id).exclude(cash_point=cp).update(is_default=False)
                messages.success(request, 'Access saved for %s: %d user%s.' % (cp.name, len(valid), '' if len(valid) == 1 else 's'))
                if refused:
                    messages.warning(request, '%d user%s of another branch %s left out: a counter can only be given to users of its own branch (or staff).'
                                     % (refused, '' if refused == 1 else 's', 'was' if refused == 1 else 'were'))
        except CD.RuleError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, 'Could not save: %s' % e)
        return _cp_back(request, org_id)

    # ---- list: every cash point of the organization, grouped by branch
    bf = request.GET.get('b') or ''
    bf = int(bf) if bf.isdigit() and int(bf) in bname else None
    sfilter = request.GET.get('store') or ''
    all_points = list(CashPoint.objects.filter(org_id=org_id).order_by('name')) if org_id else []
    users = list(User.objects.filter(org_id=org_id, is_active=True).order_by('first_name', 'username')) if org_id else []
    acc = {}
    for a in CashPointAccess.objects.filter(cash_point__in=all_points):
        acc.setdefault(a.cash_point_id, {})[a.user_id] = a.is_default
    try:
        from store_setup.models import store
        stores = [dict(store_id=x['store_id'], store_name=x['store_name'] or 'Store %s' % x['store_id'])
                  for x in store.objects.filter(org_id=org_id, is_active=True).order_by('store_name').values('store_id', 'store_name')] if org_id else []
    except Exception:
        stores = []
    sname = {x['store_id']: x['store_name'] for x in stores}
    uname_of = {u.pk: CD.uname(u) for u in users}
    for cp in all_points:
        mine = acc.get(cp.pk, {})
        cp.branch_name = bname.get(cp.branch_id, 'Branch %s' % cp.branch_id)
        cp.users_n = len(mine)
        cp.user_names = [uname_of[uid] for uid in mine if uid in uname_of]
        cp.user_initials = [''.join(w[0] for w in n.split()[:2]).upper() for n in cp.user_names[:4]]
        rows, wrong = [], []
        for u in users:
            ub = int(u.branch_id) if getattr(u, 'branch_id', None) else None
            staff = bool(u.is_staff or u.is_superuser)
            r = dict(u=u, name=uname_of[u.pk], has=u.pk in mine, default=mine.get(u.pk, False), staff=staff,
                     ubranch=bname.get(ub, '') if ub else 'All branches')
            if ub and ub != int(cp.branch_id) and not staff:
                if r['has']:
                    wrong.append(r)   # old access given to another branch's user: shown so the admin sees it goes away on save
                continue
            rows.append(r)
        rows.sort(key=lambda r: (not r['has'], r['staff'], r['ubranch'] == 'All branches', r['name'].lower()))
        cp.rows, cp.wrong_rows = rows, wrong
        cp.form_keys = CD.cp_forms(cp)
        cp.form_names = [CD.FORM_LABEL[k].split(' (')[0] for k in cp.form_keys]
        cp.store_ids = CD.cp_store_ids(cp)
        cp.default_store = CD.cp_default_store(cp)
        cp.store_list = [dict(id=x, name=sname.get(x, 'Store %s' % x), default=(x == cp.default_store and len(cp.store_ids) > 1)) for x in cp.store_ids]
    # branch tabs count every cash point; the store filter narrows the list below
    tabs = [dict(id=b['branch_id'], name=b['branch_name'], n=sum(1 for c in all_points if c.branch_id == b['branch_id'])) for b in sc['branches']]
    points = [c for c in all_points if bf is None or c.branch_id == bf]
    if sfilter == 'none':
        points = [c for c in points if not c.store_ids]
    elif sfilter.isdigit():
        points = [c for c in points if int(sfilter) in c.store_ids]
    groups = []
    for b in sc['branches']:
        rows = [c for c in points if c.branch_id == b['branch_id']]
        if rows or (bf == b['branch_id'] and not sfilter):
            groups.append(dict(id=b['branch_id'], name=b['branch_name'], points=rows, active=sum(1 for c in rows if c.is_active)))
    stats = dict(total=len(all_points), active=sum(1 for c in all_points if c.is_active), branches=len({c.branch_id for c in all_points}),
                 users=len({uid for m in acc.values() for uid in m}), no_store=sum(1 for c in all_points if not c.store_ids),
                 stores=len({s for c in all_points for s in c.store_ids}))
    org_name = next((o['org_name'] for o in sc['orgs'] if o['org_id'] == org_id), '')
    def_branch = bf or (int(request.user.branch_id) if getattr(request.user, 'branch_id', None) and int(request.user.branch_id) in bname else None) \
        or (sc['branches'][0]['branch_id'] if sc['branches'] else None)
    return render(request, 'finance_accounts/cash_points.html', _ctx(
        request, sc, 'cashpoints', points=points, groups=groups, tabs=tabs, bf=bf, stores=stores, sfilter=sfilter, forms=CD.FORMS,
        stats=stats, org_name=org_name, def_branch=def_branch, open_panel=request.GET.get('open', '')))
