"""Branch-wise daily cash position for the old billing reports (Collections Report, Billing Report Dashboard, 7-day status ...).

    Opening Cash  = previous day's counted closing cash + extra cash brought in when the day was opened
    Cash on Hand  = Opening Cash + the report's "Remaining Collection" (all cash in - all cash out of the period)

The previous day's closing is the cash counted at Day Close (Accounts > Day Close), so the figure always follows the drawer.
"""
from datetime import date as _date, datetime as _dt, timedelta

from django.utils import timezone

from .models import DayBook
from .posting import postings, ZERO

SKIP = ('DAY_EXTRA', 'DAY_DIFF', 'DAY_OPENADJ')


def _d(v):
    if isinstance(v, _dt):
        return v.date()
    if isinstance(v, _date):
        return v
    return _dt.strptime(str(v)[:10], '%Y-%m-%d').date()


def _flows(org_id, branch_id, d1, d2, skip=SKIP, cp=0):
    """Sum of every cash-drawer movement of the branch (or of one cash point, cp > 0) between two dates (inclusive)."""
    if d1 > d2:
        return ZERO
    rows = [p for p in postings(org_id, branch_id, d1, d2) if p.key == 'cash' and p.src not in skip]
    if cp:
        from .cashdesk import cp_resolver, cp_rollup
        of = cp_resolver(org_id, branch_id, d1, d2)
        eff = cp_rollup(branch_id, d1, d2)
        rows = [p for p in rows if eff(of(p), p.date) == cp]
    return sum((p.amount for p in rows), ZERO)


def _opening_cp(org_id, branch_id, d, cp):
    """Cash of one cash point at the start of day d (before its extra opening cash)."""
    day = DayBook.objects.filter(branch_id=branch_id, cash_point_id=cp, date=d).first()
    if day:
        return day.carry_forward
    last = DayBook.objects.filter(branch_id=branch_id, cash_point_id=cp, date__lt=d).order_by('-date').first()
    if not last:
        return ZERO
    later = _flows(org_id, branch_id, last.date + timedelta(days=1), d - timedelta(days=1), skip=('DAY_OPENADJ',), cp=cp)
    if last.status == DayBook.CLOSED:
        return last.counted + later
    return last.opening_cash + _flows(org_id, branch_id, last.date, last.date, cp=cp) + later


def opening_before(org_id, branch_id, d):
    """Cash in the branch drawer at the start of day d, before any extra cash of that day. Day Close is for the whole branch
    (all cash points together), so days opened earlier per cash point are read as branch days."""
    from .cashdesk import legacy_cash_on_hand, branch_day, last_closed_day
    day = branch_day(branch_id, d)
    if day:
        return day.carry_forward
    last_date = DayBook.objects.filter(branch_id=branch_id, date__lt=d).order_by('-date').values_list('date', flat=True).first()
    if last_date:
        later = _flows(org_id, branch_id, last_date + timedelta(days=1), d - timedelta(days=1), skip=('DAY_OPENADJ',))
        last = branch_day(branch_id, last_date)
        if last.status == DayBook.CLOSED:
            return last_closed_day(branch_id, last_date + timedelta(days=1)).counted + later   # counted cash of the last closed day + every movement after it
        return last.opening_cash + _flows(org_id, branch_id, last_date, last_date) + later
    first = DayBook.objects.filter(branch_id=branch_id, date__gt=d).order_by('date', 'cash_point_id').first()
    if first:
        return first.carry_forward - _flows(org_id, branch_id, d, first.date - timedelta(days=1))
    # Day Close not used yet in this branch: work back from today's cash-on-hand figure
    today = timezone.localdate()
    if d > today:
        return legacy_cash_on_hand(org_id, branch_id)
    return legacy_cash_on_hand(org_id, branch_id) - _flows(org_id, branch_id, d, today)


def cash_position(org_id, branch_id, d_from, d_to=None, remaining=None):
    """Figures for the report footer. remaining: the report's own 'Remaining Collection' (cash in - cash out) for the period."""
    r2 = lambda x: round(float(x or 0), 2)
    out = dict(prev_closing_cash=0, extra_opening_cash=0, opening_cash=0, day_status='', counted_closing_cash=None, short_over=None)
    if not org_id or not branch_id:
        out['total_cash_on_hand'] = r2(remaining)
        return out
    try:
        org_id, branch_id = int(org_id), int(branch_id)
        d1 = _d(d_from)
        d2 = _d(d_to or d_from)
        if d1 > d2:
            d1, d2 = d2, d1
        prev = opening_before(org_id, branch_id, d1)
        days = list(DayBook.objects.filter(branch_id=branch_id, date__range=(d1, d2)).order_by('date', '-status', '-id'))
        seen = set()
        days = [x for x in days if not (x.date in seen or seen.add(x.date))]   # one day per date (the branch day)
        extra = sum((x.extra_cash for x in days), ZERO)
        opening = prev + extra
        if remaining is None:
            remaining = _flows(org_id, branch_id, d1, d2)
        last = None
        for x in days:
            if x.date == d2:
                last = x if (last is None or x.status != DayBook.CLOSED) else last
        out.update(prev_closing_cash=r2(prev), extra_opening_cash=r2(extra), opening_cash=r2(opening),
                   total_cash_on_hand=r2(float(opening) + float(remaining or 0)),
                   cash_on_hand_date=d2.strftime('%Y-%m-%d'), is_range=(d1 != d2))
        if d1 != d2:
            # Date range: cash on hand is the drawer position of the LAST date only (same as running the report for that
            # one day), not period opening + the whole period's collection, which kept growing with a longer range and
            # skipped every Day Close count in between.
            last_prev = opening_before(org_id, branch_id, d2)
            last_extra = sum((x.extra_cash for x in days if x.date == d2), ZERO)
            last_flow = _flows(org_id, branch_id, d2, d2)
            out.update(last_day_opening_cash=r2(last_prev + last_extra), last_day_remaining=r2(last_flow),
                       total_cash_on_hand=r2(last_prev + last_extra + last_flow))
        if not last:
            out['day_status'] = 'Day not opened'
        elif last.status == DayBook.CLOSED:
            out.update(day_status='Closed', counted_closing_cash=r2(last.counted), short_over=r2(last.difference))
        else:
            out['day_status'] = 'Open (not closed yet)'
    except Exception as e:  # a report must never break because of this footer
        print('cash_position error:', e)
        out['total_cash_on_hand'] = r2(remaining)
    return out
