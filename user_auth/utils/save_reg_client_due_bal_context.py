import json
import os
from django.conf import settings
from django.db import models
from django.http import JsonResponse
from django.db.models.functions import Coalesce
from django.db.models import OuterRef, Subquery
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.db.models import Q, F, Sum, Prefetch, ExpressionWrapper, fields, FloatField, Value
from clients_transection.models import opening_balance, paymentsdtls
from item_pos.models import invoicedtl_list, payment_list, rent_others_exps, without_invoice_collection
from local_purchase.models import local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receivedtl
from registrations.models import in_registrations


@login_required
@require_POST
def save_reg_client_due_bal_for_json(request):
    try:
        body   = json.loads(request.body)
        org_id = body.get('org_id')
        # reg_id আসলে এখন optional — না আসলে সব fetch করবো
        reg_ids = body.get('reg_id', [])

        # ✅ reg_ids খালি হলে org_id দিয়ে সব reg_id DB থেকে নাও
        if not reg_ids and org_id:
            reg_ids = list(
                in_registrations.objects
                .filter(org_id=org_id)
                .values_list('reg_id', flat=True)
            )

        result = _compute_and_save(org_id=org_id, reg_ids=reg_ids)

        return JsonResponse({
            'success': True,
            'message': f'{len(result)} টি client এর balance sync সম্পন্ন হয়েছে।',
            'data'   : result,
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e),
        }, status=500)


def save_reg_client_due_bal_direct(org_id=None, reg_ids=None):
    """
    Call this directly (without a request object) to save balances.
    e.g. from management commands, signals, or background tasks.
    
    Args:
        org_id  : str or int
        reg_ids : list of str or int. If None or empty → saves all together with empty list.
    """
    return _compute_and_save(org_id=org_id, reg_ids=reg_ids or [])


# ─────────────────────────────────────────────
# Core logic (shared by both entry points)
# ─────────────────────────────────────────────

def _compute_and_save(org_id, reg_ids):
    """
    Computes balance for every reg_id in reg_ids, then:
      1. Saves individual file  → reg_client_due_bal/{reg_id}.json
      2. Saves combined file    → reg_client_due_bal/reg_client_due_bal.json
    
    Returns the sorted balances_list.
    """
    org_id_int = None
    if org_id is not None:
        try:
            org_id_int = int(org_id)
        except (ValueError, TypeError):
            org_id_int = None

    balances_list = []

    # speed: all clients are calculated together (one query per table for ALL reg_ids);
    # the old code ran ~30 queries for EVERY client. Same SQL sums, same + order -> same balance.
    reg_id_ints = []
    for reg_id in reg_ids:
        try:
            reg_id_ints.append(int(reg_id))
        except (ValueError, TypeError):
            continue

    bulk = _calc_balances_bulk(org_id_int, list(dict.fromkeys(reg_id_ints)))

    for reg_id_int in reg_id_ints:
        balances_list.append({
            "reg_id": reg_id_int,
            "org_id": org_id_int,
            "balance": bulk[reg_id_int],
        })

    # ── Sort by balance descending ──────────────────────────────────────────
    balances_list = sorted(balances_list, key=lambda x: x["balance"], reverse=True)

    # ── Prepare save directory ──────────────────────────────────────────────
    save_dir = os.path.join(settings.BASE_DIR, "reg_client_due_bal")
    os.makedirs(save_dir, exist_ok=True)

    # ── 1. Save INDIVIDUAL file per reg_id ─────────────────────────────────
    for item in balances_list:
        individual_path = os.path.join(save_dir, f"{item['reg_id']}.json")
        with open(individual_path, "w", encoding="utf-8") as f:
            json.dump(item, f, indent=4, ensure_ascii=False)

    # ── 2. Save ALL combined into one file ─────────────────────────────────
    all_path = os.path.join(save_dir, "reg_client_due_bal.json")
    with open(all_path, "w", encoding="utf-8") as f:
        json.dump(balances_list, f, indent=4, ensure_ascii=False)

    return balances_list


def _calc_balance_for_reg(org_id_int, reg_id_int):
    """
    Calculates total debit/credit for a single reg_id and returns a dict:
        { "reg_id": ..., "org_id": ..., "balance": ... }
    """
    total_debit = 0.0
    total_credit = 0.0

    # ── Opening Balance ─────────────────────────────────────────────────────
    opening_debit_qs = opening_balance.objects.filter(reg_id=reg_id_int, is_debited=True)
    opening_credit_qs = opening_balance.objects.filter(reg_id=reg_id_int, is_credited=True)
    if org_id_int:
        opening_debit_qs = opening_debit_qs.filter(org_id=org_id_int)
        opening_credit_qs = opening_credit_qs.filter(org_id=org_id_int)

    total_debit  += opening_debit_qs.aggregate(Sum('opb_amount'))['opb_amount__sum'] or 0.0
    total_credit += opening_credit_qs.aggregate(Sum('opb_amount'))['opb_amount__sum'] or 0.0

    # ── Payments Details (debit) ────────────────────────────────────────────
    payments_qs = paymentsdtls.objects.filter(reg_id=reg_id_int, is_reg_client=True)
    if org_id_int:
        payments_qs = payments_qs.filter(org_id=org_id_int)
    total_debit += payments_qs.aggregate(Sum('pay_amount'))['pay_amount__sum'] or 0.0

    # ── Without Invoice Collection (credit) ────────────────────────────────
    woinvcoll_qs = without_invoice_collection.objects.filter(reg_id=reg_id_int)
    if org_id_int:
        woinvcoll_qs = woinvcoll_qs.filter(org_id=org_id_int)
    total_credit += woinvcoll_qs.aggregate(Sum('collection_amt'))['collection_amt__sum'] or 0.0

    # ── Manual Return Receive ───────────────────────────────────────────────
    _mrr_base = dict(
        manu_ret_rec_id__id_org=org_id_int,
        manu_ret_rec_id__reg_id=reg_id_int,
        manu_ret_rec_id__is_approved=True,
    )
    _mrr_expr = Sum(
        F('unit_price') * F('manu_ret_rec_qty') *
        (Value(100.0, output_field=FloatField()) - Coalesce(F('dis_percentage'), Value(0.0, output_field=FloatField()))) /
        Value(100.0, output_field=FloatField()),
        output_field=FloatField()
    )

    credit_mrr = manual_return_receivedtl.objects.filter(
        **_mrr_base, manu_ret_rec_id__is_credit=True
    ).aggregate(total=_mrr_expr)['total'] or 0.0
    total_credit += credit_mrr

    non_credit_mrr = manual_return_receivedtl.objects.filter(
        **_mrr_base, manu_ret_rec_id__is_credit=False
    ).aggregate(total=_mrr_expr)['total'] or 0.0
    total_debit  += non_credit_mrr   # goes both sides
    total_credit += non_credit_mrr

    # ── Local Purchase ──────────────────────────────────────────────────────
    _lp_base = dict(
        lp_id__id_org=org_id_int,
        lp_id__reg_id=reg_id_int,
        lp_id__is_approved=True,
    )
    _lp_expr = Sum(
        F('unit_price') * F('lp_rec_qty') *
        (Value(100.0, output_field=FloatField()) - Coalesce(F('dis_percentage'), Value(0.0, output_field=FloatField()))) /
        Value(100.0, output_field=FloatField()),
        output_field=FloatField()
    )

    credit_lp = local_purchasedtl.objects.filter(
        **_lp_base, lp_id__is_credit=True
    ).aggregate(total=_lp_expr)['total'] or 0.0
    total_credit += credit_lp

    non_credit_lp = local_purchasedtl.objects.filter(
        **_lp_base, lp_id__is_credit=False
    ).aggregate(total=_lp_expr)['total'] or 0.0
    total_debit  += non_credit_lp
    total_credit += non_credit_lp

    # ── LP Return (Subqueries for price/dis) ───────────────────────────────
    lp_price_sq = Subquery(
        local_purchasedtl.objects.filter(
            lp_id=OuterRef('lp_id'), item_id=OuterRef('item_id')
        ).values('unit_price')[:1]
    )
    lp_dis_sq = Subquery(
        local_purchasedtl.objects.filter(
            lp_id=OuterRef('lp_id'), item_id=OuterRef('item_id')
        ).values('dis_percentage')[:1]
    )
    _lp_ret_base = dict(
        lp_id__id_org=org_id_int,
        lp_id__reg_id=reg_id_int,
        lp_id__is_approved=True,
        is_returned=True,
    )
    _lp_ret_expr = Sum(
        F('lp_return_qty') * F('unit_price') *
        (Value(100.0, output_field=FloatField()) - F('dis_percentage')) /
        Value(100.0, output_field=FloatField()),
        output_field=FloatField()
    )

    def _annotated_lp_ret(filters):
        return lp_return_details.objects.filter(**filters).annotate(
            unit_price=Coalesce(lp_price_sq, Value(0.0, output_field=FloatField())),
            dis_percentage=Coalesce(lp_dis_sq, Value(0.0, output_field=FloatField())),
        )

    credit_lp_ret = _annotated_lp_ret({**_lp_ret_base, 'lp_id__is_credit': True}).aggregate(total=_lp_ret_expr)['total'] or 0.0
    total_debit += credit_lp_ret

    non_credit_lp_ret = _annotated_lp_ret({**_lp_ret_base, 'lp_id__is_credit': False}).aggregate(total=_lp_ret_expr)['total'] or 0.0
    total_debit  += non_credit_lp_ret
    total_credit += non_credit_lp_ret

    # ── LP Return Cancels ───────────────────────────────────────────────────
    _lp_can_base = dict(
        lp_id__id_org=org_id_int,
        lp_id__reg_id=reg_id_int,
        lp_id__is_approved=True,
        is_canceled=True,
    )
    _lp_can_expr = Sum(
        F('is_cancel_qty') * F('unit_price') *
        (Value(100.0, output_field=FloatField()) - F('dis_percentage')) /
        Value(100.0, output_field=FloatField()),
        output_field=FloatField()
    )

    def _annotated_lp_can(filters):
        return lp_return_details.objects.filter(**filters).annotate(
            unit_price=Coalesce(lp_price_sq, Value(0.0, output_field=FloatField())),
            dis_percentage=Coalesce(lp_dis_sq, Value(0.0, output_field=FloatField())),
        )

    credit_lp_can = _annotated_lp_can({**_lp_can_base, 'lp_id__is_credit': True}).aggregate(total=_lp_can_expr)['total'] or 0.0
    total_credit += credit_lp_can

    non_credit_lp_can = _annotated_lp_can({**_lp_can_base, 'lp_id__is_credit': False}).aggregate(total=_lp_can_expr)['total'] or 0.0
    total_debit  += non_credit_lp_can
    total_credit += non_credit_lp_can

    # ── Invoices (net bill → debit) ─────────────────────────────────────────
    inv_dtl_qs = invoicedtl_list.objects.filter(
        inv_id__org_id=org_id_int, inv_id__reg_id=reg_id_int
    )
    item_total_sum   = inv_dtl_qs.aggregate(total=Sum(F('sales_rate') * F('qty'), output_field=FloatField()))['total'] or 0.0
    item_w_dis_sum   = inv_dtl_qs.aggregate(Sum('item_w_dis'))['item_w_dis__sum'] or 0.0
    gross_dis_sum    = inv_dtl_qs.aggregate(Sum('gross_dis'))['gross_dis__sum'] or 0.0
    gross_vat_sum    = inv_dtl_qs.aggregate(Sum('gross_vat_tax'))['gross_vat_tax__sum'] or 0.0

    cost_qs  = rent_others_exps.objects.filter(inv_id__org_id=org_id_int, inv_id__reg_id=reg_id_int, is_buyer=True)
    cost_sum = cost_qs.aggregate(Sum('other_exps_amt'))['other_exps_amt__sum'] or 0.0

    total_net_bill = (item_total_sum + gross_vat_sum + cost_sum) - (item_w_dis_sum + gross_dis_sum)
    total_debit += total_net_bill

    # ── Invoice Cancels (can_net_bill → credit) ─────────────────────────────
    cancel_item_sum = inv_dtl_qs.aggregate(
        total=Sum(F('sales_rate') * F('is_cancel_qty'), output_field=FloatField())
    )['total'] or 0.0
    can_item_w_dis = inv_dtl_qs.aggregate(
        total=Sum((F('item_w_dis') / F('qty')) * F('is_cancel_qty'), filter=Q(qty__gt=0), output_field=FloatField())
    )['total'] or 0.0
    can_gross_dis = inv_dtl_qs.aggregate(
        total=Sum((F('gross_dis') / F('qty')) * F('is_cancel_qty'), filter=Q(qty__gt=0), output_field=FloatField())
    )['total'] or 0.0
    can_vat = inv_dtl_qs.aggregate(
        total=Sum((F('gross_vat_tax') / F('qty')) * F('is_cancel_qty'), filter=Q(qty__gt=0), output_field=FloatField())
    )['total'] or 0.0

    total_can_net_bill = (cancel_item_sum + can_vat) - (can_item_w_dis + can_gross_dis)
    total_credit += total_can_net_bill

    # ── Invoice Payments ────────────────────────────────────────────────────
    def _pay(mode):
        return payment_list.objects.filter(
            inv_id__org_id=org_id_int, inv_id__reg_id=reg_id_int, collection_mode=mode
        ).aggregate(Sum('pay_amt'))['pay_amt__sum'] or 0.0

    total_credit += _pay("1")   # mode 1 → credit
    total_credit += _pay("2")   # mode 2 → credit
    total_debit  += _pay("3")   # mode 3 → debit

    # ── Final balance ────────────────────────────────────────────────────────
    balance = round(total_debit - total_credit, 2)

    return {
        "reg_id": reg_id_int,
        "org_id": org_id_int,
        "balance": balance,
    }


def _calc_balances_bulk(org_id_int, reg_id_ints, chunk_size=500):
    """
    Fast version of _calc_balance_for_reg() for MANY reg_ids at once.
    Every amount is the SAME SQL Sum(...) as _calc_balance_for_reg(), only grouped by reg_id
    (one query per table for all clients instead of ~30 queries per client), and the per-client
    debit / credit are added up in exactly the same order -> identical balance.

    Returns { reg_id_int: balance }
    """
    result = {}
    for i in range(0, len(reg_id_ints), chunk_size):
        result.update(_calc_balances_chunk(org_id_int, reg_id_ints[i:i + chunk_size]))
    return result


def _grouped(qs, group_field, agg_expr):
    """{group value: aggregated value} for one grouped aggregate query."""
    return {
        row[group_field]: row['total']
        for row in qs.values(group_field).order_by().annotate(total=agg_expr)
    }


def _calc_balances_chunk(org_id_int, ids):
    if not ids:
        return {}

    _f100 = Value(100.0, output_field=FloatField())
    _f0 = Value(0.0, output_field=FloatField())

    # ── Opening Balance ─────────────────────────────────────────────────────
    opening_debit_qs = opening_balance.objects.filter(reg_id__in=ids, is_debited=True)
    opening_credit_qs = opening_balance.objects.filter(reg_id__in=ids, is_credited=True)
    if org_id_int:
        opening_debit_qs = opening_debit_qs.filter(org_id=org_id_int)
        opening_credit_qs = opening_credit_qs.filter(org_id=org_id_int)
    opening_debit = _grouped(opening_debit_qs, 'reg_id', Sum('opb_amount'))
    opening_credit = _grouped(opening_credit_qs, 'reg_id', Sum('opb_amount'))

    # ── Payments Details (debit) ────────────────────────────────────────────
    payments_qs = paymentsdtls.objects.filter(reg_id__in=ids, is_reg_client=True)
    if org_id_int:
        payments_qs = payments_qs.filter(org_id=org_id_int)
    payments = _grouped(payments_qs, 'reg_id', Sum('pay_amount'))

    # ── Without Invoice Collection (credit) ────────────────────────────────
    woinvcoll_qs = without_invoice_collection.objects.filter(reg_id__in=ids)
    if org_id_int:
        woinvcoll_qs = woinvcoll_qs.filter(org_id=org_id_int)
    woinvcoll = _grouped(woinvcoll_qs, 'reg_id', Sum('collection_amt'))

    # ── Manual Return Receive ───────────────────────────────────────────────
    _mrr_base = dict(
        manu_ret_rec_id__id_org=org_id_int,
        manu_ret_rec_id__reg_id__in=ids,
        manu_ret_rec_id__is_approved=True,
    )
    _mrr_expr = Sum(
        F('unit_price') * F('manu_ret_rec_qty') *
        (_f100 - Coalesce(F('dis_percentage'), _f0)) / _f100,
        output_field=FloatField()
    )
    _mrr_g = 'manu_ret_rec_id__reg_id'
    credit_mrr = _grouped(manual_return_receivedtl.objects.filter(**_mrr_base, manu_ret_rec_id__is_credit=True), _mrr_g, _mrr_expr)
    non_credit_mrr = _grouped(manual_return_receivedtl.objects.filter(**_mrr_base, manu_ret_rec_id__is_credit=False), _mrr_g, _mrr_expr)

    # ── Local Purchase ──────────────────────────────────────────────────────
    _lp_base = dict(
        lp_id__id_org=org_id_int,
        lp_id__reg_id__in=ids,
        lp_id__is_approved=True,
    )
    _lp_expr = Sum(
        F('unit_price') * F('lp_rec_qty') *
        (_f100 - Coalesce(F('dis_percentage'), _f0)) / _f100,
        output_field=FloatField()
    )
    _lp_g = 'lp_id__reg_id'
    credit_lp = _grouped(local_purchasedtl.objects.filter(**_lp_base, lp_id__is_credit=True), _lp_g, _lp_expr)
    non_credit_lp = _grouped(local_purchasedtl.objects.filter(**_lp_base, lp_id__is_credit=False), _lp_g, _lp_expr)

    # ── LP Return / LP Return Cancel (Subqueries for price/dis) ────────────
    lp_price_sq = Subquery(
        local_purchasedtl.objects.filter(
            lp_id=OuterRef('lp_id'), item_id=OuterRef('item_id')
        ).values('unit_price')[:1]
    )
    lp_dis_sq = Subquery(
        local_purchasedtl.objects.filter(
            lp_id=OuterRef('lp_id'), item_id=OuterRef('item_id')
        ).values('dis_percentage')[:1]
    )

    def _annotated_lp_ret(filters):
        return lp_return_details.objects.filter(**filters).annotate(
            unit_price=Coalesce(lp_price_sq, _f0),
            dis_percentage=Coalesce(lp_dis_sq, _f0),
        )

    _lp_ret_base = dict(_lp_base, is_returned=True)
    _lp_ret_expr = Sum(
        F('lp_return_qty') * F('unit_price') * (_f100 - F('dis_percentage')) / _f100,
        output_field=FloatField()
    )
    credit_lp_ret = _grouped(_annotated_lp_ret({**_lp_ret_base, 'lp_id__is_credit': True}), _lp_g, _lp_ret_expr)
    non_credit_lp_ret = _grouped(_annotated_lp_ret({**_lp_ret_base, 'lp_id__is_credit': False}), _lp_g, _lp_ret_expr)

    _lp_can_base = dict(_lp_base, is_canceled=True)
    _lp_can_expr = Sum(
        F('is_cancel_qty') * F('unit_price') * (_f100 - F('dis_percentage')) / _f100,
        output_field=FloatField()
    )
    credit_lp_can = _grouped(_annotated_lp_ret({**_lp_can_base, 'lp_id__is_credit': True}), _lp_g, _lp_can_expr)
    non_credit_lp_can = _grouped(_annotated_lp_ret({**_lp_can_base, 'lp_id__is_credit': False}), _lp_g, _lp_can_expr)

    # ── Invoices (net bill → debit) + Invoice Cancels (→ credit) ────────────
    # one grouped query with all 8 sums (each is the same Sum as the old separate aggregate)
    _inv_g = 'inv_id__reg_id'
    inv_rows = {
        row[_inv_g]: row
        for row in invoicedtl_list.objects.filter(inv_id__org_id=org_id_int, inv_id__reg_id__in=ids)
        .values(_inv_g).order_by().annotate(
            item_total_sum=Sum(F('sales_rate') * F('qty'), output_field=FloatField()),
            item_w_dis_sum=Sum('item_w_dis'),
            gross_dis_sum=Sum('gross_dis'),
            gross_vat_sum=Sum('gross_vat_tax'),
            cancel_item_sum=Sum(F('sales_rate') * F('is_cancel_qty'), output_field=FloatField()),
            can_item_w_dis=Sum((F('item_w_dis') / F('qty')) * F('is_cancel_qty'), filter=Q(qty__gt=0), output_field=FloatField()),
            can_gross_dis=Sum((F('gross_dis') / F('qty')) * F('is_cancel_qty'), filter=Q(qty__gt=0), output_field=FloatField()),
            can_vat=Sum((F('gross_vat_tax') / F('qty')) * F('is_cancel_qty'), filter=Q(qty__gt=0), output_field=FloatField()),
        )
    }
    cost = _grouped(
        rent_others_exps.objects.filter(inv_id__org_id=org_id_int, inv_id__reg_id__in=ids, is_buyer=True),
        _inv_g, Sum('other_exps_amt')
    )

    # ── Invoice Payments ────────────────────────────────────────────────────
    pay_by_mode = {}
    for row in payment_list.objects.filter(
            inv_id__org_id=org_id_int, inv_id__reg_id__in=ids, collection_mode__in=["1", "2", "3"]
    ).values(_inv_g, 'collection_mode').order_by().annotate(total=Sum('pay_amt')):
        pay_by_mode[(row[_inv_g], row['collection_mode'])] = row['total']

    # ── Per client: same additions, same order as _calc_balance_for_reg() ──
    out = {}
    for rid in ids:
        def g(d):
            return d.get(rid) or 0.0

        total_debit = 0.0
        total_credit = 0.0

        total_debit += g(opening_debit)
        total_credit += g(opening_credit)

        total_debit += g(payments)

        total_credit += g(woinvcoll)

        total_credit += g(credit_mrr)
        v = g(non_credit_mrr)
        total_debit += v
        total_credit += v

        total_credit += g(credit_lp)
        v = g(non_credit_lp)
        total_debit += v
        total_credit += v

        total_debit += g(credit_lp_ret)
        v = g(non_credit_lp_ret)
        total_debit += v
        total_credit += v

        total_credit += g(credit_lp_can)
        v = g(non_credit_lp_can)
        total_debit += v
        total_credit += v

        r = inv_rows.get(rid) or {}
        item_total_sum = r.get('item_total_sum') or 0.0
        item_w_dis_sum = r.get('item_w_dis_sum') or 0.0
        gross_dis_sum = r.get('gross_dis_sum') or 0.0
        gross_vat_sum = r.get('gross_vat_sum') or 0.0
        cost_sum = g(cost)
        total_net_bill = (item_total_sum + gross_vat_sum + cost_sum) - (item_w_dis_sum + gross_dis_sum)
        total_debit += total_net_bill

        cancel_item_sum = r.get('cancel_item_sum') or 0.0
        can_item_w_dis = r.get('can_item_w_dis') or 0.0
        can_gross_dis = r.get('can_gross_dis') or 0.0
        can_vat = r.get('can_vat') or 0.0
        total_can_net_bill = (cancel_item_sum + can_vat) - (can_item_w_dis + can_gross_dis)
        total_credit += total_can_net_bill

        total_credit += pay_by_mode.get((rid, "1")) or 0.0
        total_credit += pay_by_mode.get((rid, "2")) or 0.0
        total_debit += pay_by_mode.get((rid, "3")) or 0.0

        out[rid] = round(total_debit - total_credit, 2)

    return out
