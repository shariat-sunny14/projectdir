"""
Branch-wise daily invoice number (invoice_list.inv_no).

Format:  <branch_no><DDMMYYYY><4-digit daily sequence>
Example: branch_no "01", 26 Nov 2026, first bill of the day -> "01261120260001"

The sequence starts again from 0001 every day, separately for every branch.
inv_id stays the internal primary key; inv_no is what users see, search and scan.
"""
from datetime import date, datetime

from django.db.models.functions import Length
from django.http import Http404

SEQ_WIDTH = 4
DEFAULT_BRANCH_CODE = '00'  # used only when a branch has no branch_no set


def branch_code(branch_no):
    code = str(branch_no or '').strip()
    return code or DEFAULT_BRANCH_CODE


def to_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        return datetime.strptime(value[:10], '%Y-%m-%d').date()
    return datetime.now().date()


def inv_no_prefix(branch_no, inv_date):
    return f"{branch_code(branch_no)}{to_date(inv_date).strftime('%d%m%Y')}"


def format_inv_no(branch_no, inv_date, seq):
    return f"{inv_no_prefix(branch_no, inv_date)}{int(seq):0{SEQ_WIDTH}d}"


def next_inv_no(model, branch_pk, branch_no, inv_date):
    """
    Next free number for this branch + day. Call it inside transaction.atomic()
    after locking the branch row (see invoice_list.save) so two tills of the
    same branch cannot read the same "last" number.
    """
    inv_date = to_date(inv_date)
    prefix = inv_no_prefix(branch_no, inv_date)
    last = (
        model.objects
        .filter(branch_id=branch_pk, invoice_date=inv_date, inv_no__startswith=prefix)
        .annotate(_len=Length('inv_no'))
        .order_by('-_len', '-inv_no')
        .values_list('inv_no', flat=True)
        .first()
    )
    seq = 0
    if last:
        tail = last[len(prefix):]
        if tail.isdigit():
            seq = int(tail)
    return format_inv_no(branch_no, inv_date, seq + 1)


# ---------------------------------------------------------------------------
# Lookups used by every UI search box / scanned barcode
# ---------------------------------------------------------------------------
def resolve_invoice_pk(value):
    """
    Turn what the user typed or scanned into the internal inv_id.
    Looks up inv_no first (any letter case); falls back to the old inv_id so links and
    receipts printed before inv_no existed still work.
    Returns None if nothing matches.
    """
    from item_pos.models import invoice_list  # local import: avoid circular import

    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    pk = invoice_list.objects.filter(inv_no=text).values_list('inv_id', flat=True).first()
    if pk is not None:
        return pk
    # small / capital letters do not matter: "rb1011220260001" finds "RB1011220260001"
    pk = invoice_list.objects.filter(inv_no__iexact=text).values_list('inv_id', flat=True).first()
    if pk is not None:
        return pk
    if text.isdigit():
        pk = invoice_list.objects.filter(inv_id=int(text)).values_list('inv_id', flat=True).first()
        if pk is not None:
            return pk
    return None


def find_invoice(value):
    """invoice_list instance for an inv_no (or old inv_id), or None."""
    from item_pos.models import invoice_list

    pk = resolve_invoice_pk(value)
    return invoice_list.objects.filter(inv_id=pk).first() if pk is not None else None


def get_invoice_or_404(value):
    invoice = find_invoice(value)
    if invoice is None:
        raise Http404('Invoice not found')
    return invoice


def display_inv_no(invoice):
    """Text to show for an invoice: inv_no, or inv_id if not numbered yet."""
    if invoice is None:
        return ''
    return invoice.inv_no or str(invoice.inv_id)
