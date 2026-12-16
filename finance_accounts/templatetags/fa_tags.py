from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def neg(v):
    try:
        return -Decimal(str(v))
    except Exception:
        return v


@register.filter
def money(v):
    """1,234.50 ; negative in brackets; blank for zero."""
    try:
        d = Decimal(str(v or 0)).quantize(Decimal('0.01'))
    except Exception:
        return v
    if d == 0:
        return ''
    s = '{:,.2f}'.format(abs(d))
    return '(%s)' % s if d < 0 else s


@register.filter
def get(d, k):
    try:
        return d.get(k)
    except Exception:
        return None


@register.filter
def uname(u):
    from finance_accounts.cashdesk import uname as _u
    return _u(u)


@register.filter
def tk(v):
    """Always a figure: 1,234.50 / -20.00 / 0.00."""
    try:
        d = Decimal(str(v or 0)).quantize(Decimal('0.01'))
    except Exception:
        return v
    return ('-' if d < 0 else '') + '{:,.2f}'.format(abs(d))
