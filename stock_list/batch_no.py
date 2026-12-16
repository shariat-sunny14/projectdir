"""
Auto Batch No for Opening Stock and Good Receive Note (Without GRN).

Format:  TBB-DD-MM-YYYY-000001   (prefix - today's date - running counter)

* The counter never resets and only goes up, so every number is unique.
* The number is reserved on the SERVER at save time (one row counter table, locked by an
  UPDATE ... last_no = last_no + n), so 2 users saving at the same moment never get the same number.
* The page only shows a preview (next number) in the Batch No box. On save, a blank box or a
  preview number (TBB-...) gets a freshly reserved number; a batch the user typed by hand is kept.
* Only the batch text is touched here. No quantity / stock is read or changed.

Prefix can be changed in settings.py:  BATCH_NO_PREFIX = 'TBB'
"""
import re

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone

from stock_list.models import batch_no_sequence

SEQ_KEY = 'batch_no'
DIGITS = 6


def get_prefix():
    return (getattr(settings, 'BATCH_NO_PREFIX', 'TBB') or 'TBB').strip().upper()


def _auto_re():
    return re.compile(r'^' + re.escape(get_prefix()) + r'-\d{2}-\d{2}-\d{4}-(\d+)$', re.IGNORECASE)


def is_auto_batch(value):
    return bool(value) and bool(_auto_re().match(str(value).strip()))


def format_batch(no, day=None):
    day = day or timezone.localdate()
    return f"{get_prefix()}-{day.strftime('%d-%m-%Y')}-{str(no).zfill(DIGITS)}"


def _detail_models():
    from opening_stock.models import opening_stockdtl
    from G_R_N_with_without.models import without_GRNdtl
    from local_purchase.models import local_purchasedtl
    return (opening_stockdtl, without_GRNdtl, local_purchasedtl)


def _seed_from_existing():
    """Highest counter already used in saved batches (so a fresh table never repeats an old number)."""
    rx = _auto_re()
    best = 0
    for model in _detail_models():
        values = (model.objects
                  .filter(item_batch__istartswith=get_prefix() + '-')
                  .values_list('item_batch', flat=True))
        for v in values.iterator():
            m = rx.match((v or '').strip())
            if m:
                best = max(best, int(m.group(1)))
    return best


def _already_used(batch):
    return any(m.objects.filter(item_batch__iexact=batch).exists() for m in _detail_models())


def _reserve_range(count):
    """Reserve `count` numbers; returns the first one. Safe for parallel saves."""
    now = timezone.now()
    with transaction.atomic():
        updated = (batch_no_sequence.objects.filter(key=SEQ_KEY)
                   .update(last_no=F('last_no') + count, updated_on=now))
        if not updated:
            seed = _seed_from_existing()
            try:
                with transaction.atomic():
                    batch_no_sequence.objects.create(key=SEQ_KEY, last_no=seed + count, updated_on=now)
            except IntegrityError:
                # someone else created the row at the same moment, just take the next numbers
                batch_no_sequence.objects.filter(key=SEQ_KEY).update(
                    last_no=F('last_no') + count, updated_on=now)
        end = batch_no_sequence.objects.get(key=SEQ_KEY).last_no
    return end - count + 1


def reserve_batch_numbers(count):
    """`count` new unique batch numbers (skips any number somebody already typed by hand)."""
    result = []
    tries = 0
    while len(result) < count and tries < 5:
        need = count - len(result)
        start = _reserve_range(need)
        for no in range(start, start + need):
            b = format_batch(no)
            if not _already_used(b):
                result.append(b)
        tries += 1
    return result


def fill_auto_batches(batches, item_ids, store_ids=None, existing=None):
    """
    Returns a new batch list for a submitted form.
      * row already saved in THIS document with the same (item, store, batch) -> kept as it is
        (editing an old line never changes its batch, so no new line / double stock)
      * blank box or a preview number (TBB-...)  -> new reserved number
      * anything the user typed by hand          -> kept
    `existing` = set of (item_id, store_id or '', batch lower) already saved in this document.
    Never raises: if the counter table is missing (migrate not run) the list comes back unchanged.
    """
    batches = list(batches)
    existing = existing or set()
    store_ids = list(store_ids) if store_ids else [''] * len(batches)

    need = []
    for i, (b, item_id) in enumerate(zip(batches, item_ids)):
        sid = store_ids[i] if i < len(store_ids) else ''
        norm = (b or '').strip()
        if (str(item_id), str(sid or ''), norm.lower()) in existing:
            continue
        if norm == '' or is_auto_batch(norm):
            need.append(i)
    if not need:
        return batches
    try:
        new_nos = reserve_batch_numbers(len(need))
    except DatabaseError as e:
        print('Auto batch no skipped:', e)
        return batches
    for i, b in zip(need, new_nos):
        batches[i] = b
    return batches


def preview_next_no():
    """Next number WITHOUT reserving it (only for showing in the form)."""
    try:
        row = batch_no_sequence.objects.filter(key=SEQ_KEY).first()
    except DatabaseError:
        row = None  # counter table not made yet (migrate not run): still show a number from saved batches
    last = row.last_no if row else _seed_from_existing()
    return last + 1


@login_required()
def getNextBatchNoAPI(request):
    try:
        next_no = preview_next_no()
    except Exception as e:
        print('Batch no preview failed:', e)
        return JsonResponse({'success': False, 'errmsg': str(e)})
    day = timezone.localdate()
    return JsonResponse({
        'success': True,
        'prefix': get_prefix(),
        'date': day.strftime('%d-%m-%Y'),
        'next_no': next_no,
        'digits': DIGITS,
        'sample': format_batch(next_no, day),
    })
