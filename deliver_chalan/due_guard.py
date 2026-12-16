# -*- coding: utf-8 -*-
"""Branch wise "Due Bill Chalan Not Allow" (Branch Setup) for the invoice delivery chalan.

branchslist.due_bill_chalan_not_allow
    False -> chalan as before (default)
    True  -> an invoice that still has due can not get a chalan until an admin approves it
             (Due Bill Chalan Approval page; one approval per invoice, can be taken back)

The due of an invoice is worked out the same way as the Invoice List does
(net bill - (collection + due collection + adjust - refund)).
"""
from django.utils import timezone

from item_pos.models import invoicedtl_list, payment_list, rent_others_exps


def _f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def blocks_due_chalan(branch):
    """True when this branch does not allow a chalan for a due bill (unless approved)."""
    return bool(branch is not None and getattr(branch, 'due_bill_chalan_not_allow', False))


def user_allowed_due_chalan(user):
    """User Setup > "Due Bill Chalan Not Allow" flag on thakle ei user due thaka invoice er chalan korte parbe
    (branch e block thakleo, approval chara). Flag off user der jonno branch er niyom e cholbe."""
    return bool(user is not None and getattr(user, 'due_bill_chalan_not_allow', False))


def listed_q(prefix=''):
    """Q for invoice querysets: Due Bill Chalan Approval page / notification e ashbe emon invoice.
    Branch flag (start date theke) othoba kono approval row ache (user flag e atke request hoyeche / approve hoyeche)."""
    from django.db.models import Q
    return (Q(**{prefix + 'branch_id__due_bill_chalan_not_allow': True}) & start_q(prefix + 'branch_id__')) | \
        Q(**{prefix + 'inv_id2due_chalan_appr__is_requested': True}) | \
        Q(**{prefix + 'inv_id2due_chalan_appr__is_approved': True})


def after_start(inv, branch):
    """Rule only for invoices from branch.due_bill_chalan_start (the day of migrate) onwards."""
    start = getattr(branch, 'due_bill_chalan_start', None)
    if start is None:
        return False
    inv_date = getattr(inv, 'invoice_date', None)
    return inv_date is not None and inv_date >= start


def start_q(prefix='branch_id__'):
    """Q for invoice querysets: invoice_date >= its branch start date."""
    from django.db.models import F, Q
    return Q(**{prefix + 'due_bill_chalan_start__isnull': False}) & Q(invoice_date__gte=F(prefix + 'due_bill_chalan_start'))


def invoice_dues(inv_ids):
    """{inv_id: (net_bill, paid, due)} for the given invoices (bulk, 3 queries per 500)."""
    ids = [int(i) for i in inv_ids if i]
    out = {}
    det, pay, cost = {}, {}, {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for d in invoicedtl_list.objects.filter(inv_id_id__in=chunk).only(
                'inv_id', 'sales_rate', 'qty', 'is_cancel_qty', 'item_w_dis', 'gross_dis', 'gross_vat_tax'):
            det.setdefault(d.inv_id_id, []).append(d)
        for p in payment_list.objects.filter(inv_id_id__in=chunk).only('inv_id', 'collection_mode', 'pay_amt'):
            pay.setdefault(p.inv_id_id, []).append(p)
        for c in rent_others_exps.objects.filter(is_buyer=True, inv_id_id__in=chunk).only('inv_id', 'other_exps_amt'):
            cost.setdefault(c.inv_id_id, []).append(c)
    for inv_id in ids:
        details = det.get(inv_id, [])
        gt = sum(_f(d.sales_rate) * _f(d.qty) for d in details)

        def part(field):
            return sum((_f(getattr(d, field)) / _f(d.qty)) * (_f(d.qty) - _f(d.is_cancel_qty)) if _f(d.qty) else 0 for d in details)
        dis = round(part('item_w_dis'), 2) + round(part('gross_dis'), 2)
        vat = round(part('gross_vat_tax'), 2)
        cancel = round(sum(_f(d.sales_rate) * _f(d.is_cancel_qty) for d in details), 2)
        costs = sum(_f(c.other_exps_amt) for c in cost.get(inv_id, []))
        net_bill = round((gt + vat + costs) - (dis + cancel), 0)
        p = pay.get(inv_id, [])
        coll = sum(_f(x.pay_amt) for x in p if str(x.collection_mode) in ('1', '2', '4'))
        refund = sum(_f(x.pay_amt) for x in p if str(x.collection_mode) == '3')
        paid = round(coll, 0) - refund
        out[inv_id] = (net_bill, paid, round(net_bill - paid, 0))
    return out


def invoice_due(inv):
    inv_id = getattr(inv, 'inv_id', inv)
    return invoice_dues([inv_id]).get(int(inv_id), (0, 0, 0))[2]


def approval_of(inv):
    from .models import due_chalan_approval
    return due_chalan_approval.objects.filter(inv_id=inv).first()


def due_chalan_block(inv, branch=None, user=None):
    """None when a chalan may go, else {'due': amount, 'msg': text}.
    Branch (Branch Setup) e atkabe; User Setup e flag on user ke atkabe na. Approve hoye gele ar atkabe na."""
    if inv is None:
        return None
    if user_allowed_due_chalan(user):              # ei user due bill er chalan korte parbe
        return None
    branch = getattr(inv, 'branch_id', None) or branch
    # migrate er ager invoice branch flag e atkabe na
    by_branch = blocks_due_chalan(branch) and after_start(inv, branch)
    appr = approval_of(inv)
    if appr is not None and appr.is_approved:      # approve hoye gele ar kokhono atkabe na
        return None
    # Approval page e "Chalan Request" (approve hoyni) dekhacche emon invoice o atkabe, date jai hok
    open_req = appr is not None and appr.is_requested
    if not (by_branch or open_req):
        return None
    due = invoice_due(inv)
    if due <= 0:
        return None
    by = getattr(appr, 'requested_by', None) if open_req else None
    return {
        'due': due,
        'msg': 'এই invoice এ %s টাকা due আছে। Admin "Due Bill Chalan Approval" থেকে approve না করা পর্যন্ত chalan হবে না।' % ('{:,.0f}'.format(due)),
        # page e "Approval Request pathan" button / "request pathano hoyeche" dekhate
        'requested': bool(open_req),
        'requested_on': timezone.localtime(appr.requested_on).strftime('%d-%m-%Y %I:%M %p') if open_req and appr.requested_on else '',
        'requested_by': ((by.get_full_name() or by.username) if by else ''),
        'note': (appr.remarks or '') if open_req else '',
    }


def request_approval(inv, user, note=None):
    """Chalan atkeche: admin er kache approval chawa (Due Bill Chalan Approval page / notification e dekhabe).
    note: user er lekha karon (approval list e customer er niche dekhay)."""
    from .models import due_chalan_approval
    row = due_chalan_approval.objects.filter(inv_id=inv).first()
    if row is None:
        row = due_chalan_approval(inv_id=inv, org_id=inv.org_id, branch_id=inv.branch_id, ss_creator=user)
    elif row.is_approved:
        return row
    if not row.is_requested:
        row.is_requested = True
        row.requested_by = user
        row.requested_on = timezone.now()
    if note is not None and str(note).strip():
        row.remarks = str(note).strip()[:250]
    row.due_amt = invoice_due(inv)
    row.ss_modifier = user
    row.save()
    bust_due_alerts(getattr(inv, 'org_id_id', None))
    return row


def set_approval(inv, user, approve=True, remarks=''):
    from .models import due_chalan_approval
    row = due_chalan_approval.objects.select_for_update().filter(inv_id=inv).first()
    if row is None:
        row = due_chalan_approval(inv_id=inv, org_id=inv.org_id, branch_id=inv.branch_id, ss_creator=user)
    row.is_approved = bool(approve)
    if not approve:
        row.is_requested = False          # approval tule nile request o bondho; abar chalan atkale abar request hobe
    row.due_amt = invoice_due(inv)
    row.remarks = (remarks or '')[:250]
    row.approved_by = user if approve else None
    row.approved_on = timezone.now() if approve else None
    row.ss_modifier = user
    row.save()
    return row


# ---------- notification (billing button / bell / side menu) ----------
ALERT_SECONDS = 60


def _alert_key(org_id, branch_id):
    return 'due_chalan_alert:%s:%s' % (org_id or 0, branch_id or 0)


def bust_due_alerts(org_id):
    try:
        from django.core.cache import cache
        from organizations.models import branchslist
        keys = [_alert_key(org_id, None)] + [_alert_key(org_id, b) for b in
                                             branchslist.objects.filter(org_id=org_id).values_list('branch_id', flat=True)]
        cache.delete_many(keys)
    except Exception:
        pass


def pending_request_info(org_id, branch_id=None, days=30):
    """Notification: "Due Bill Chalan Not Allow" branch er due thaka, chalan baki, approve hoyni emon invoice
    (shesh `days` din, Due Bill Chalan Approval page er default filter er moto). Chalan request gulo upore.
    {'count': n, 'rows': [{inv_id, inv_no, branch_id, branch, customer, due, requested_on, requested_by}]}"""
    from datetime import timedelta
    from django.core.cache import cache
    from django.db.models import F, Sum, FloatField, ExpressionWrapper, OuterRef, Subquery, Value
    from django.db.models.functions import Coalesce
    from item_pos.models import invoice_list
    from .models import delivery_Chalandtl_list, due_chalan_approval
    key = _alert_key(org_id, branch_id)
    try:
        hit = cache.get(key)
        if hit is not None:
            return hit
    except Exception:
        pass
    end = timezone.localdate()
    q = invoice_list.objects.filter(listed_q(), org_id=org_id, is_cancel=False,
                                    invoice_date__gte=end - timedelta(days=days), invoice_date__lte=end)
    if branch_id:
        q = q.filter(branch_id=branch_id)
    q = q.exclude(inv_id2due_chalan_appr__is_approved=True)
    total_sq = (invoicedtl_list.objects.filter(inv_id=OuterRef('pk'), is_return=False).values('inv_id')
                .annotate(t=Sum(ExpressionWrapper(F('qty') - F('is_cancel_qty'), output_field=FloatField()))).values('t'))
    delivered_sq = (delivery_Chalandtl_list.objects.filter(inv_id=OuterRef('pk')).values('inv_id')
                    .annotate(d=Sum(ExpressionWrapper(F('deliver_qty') - F('is_cancel_qty'), output_field=FloatField()))).values('d'))
    q = q.annotate(
        total_qty=Coalesce(Subquery(total_sq, output_field=FloatField()), Value(0.0), output_field=FloatField()),
        delivered_qty=Coalesce(Subquery(delivered_sq, output_field=FloatField()), Value(0.0), output_field=FloatField()),
    ).filter(total_qty__gt=F('delivered_qty'))
    invs = list(q.select_related('branch_id', 'reg_id').order_by('-invoice_date', '-inv_id')[:1500])
    dues = invoice_dues([i.inv_id for i in invs])
    reqs = {r.inv_id_id: r for r in due_chalan_approval.objects.filter(inv_id__in=[i.inv_id for i in invs], is_requested=True)
            .select_related('requested_by')}
    rows = []
    for inv in invs:
        due = dues.get(inv.inv_id, (0, 0, 0))[2]
        if due <= 0:
            continue
        r = reqs.get(inv.inv_id)
        cust = (inv.reg_id.full_name if inv.reg_id_id else inv.customer_name) or ''
        rows.append(dict(
            inv_id=inv.inv_id, inv_no=str(inv.inv_no or inv.inv_id), branch_id=inv.branch_id_id,
            branch=inv.branch_id.branch_name if inv.branch_id_id else '', customer=cust,
            due='{:,.0f}'.format(due), is_requested=bool(r),
            requested_on=timezone.localtime(r.requested_on).strftime('%d %b %Y %I:%M %p') if r and r.requested_on else '',
            requested_by=(r.requested_by.username if r and r.requested_by_id else ''),
        ))
    rows.sort(key=lambda x: not x['is_requested'])   # chalan request (atkeche) gulo upore
    val = dict(count=len(rows), rows=rows[:50])
    try:
        cache.set(key, val, ALERT_SECONDS)
    except Exception:
        pass
    return val


def due_blocks_bulk(invs, user):
    """{inv_id: info} for the invoices of a list page whose chalan this user can not make now (due_chalan_block er eki
    niyom, bulk e). info: due, requested, requested_on, requested_by, note. Atkano na thakle dict e nai."""
    from .models import due_chalan_approval
    invs = [i for i in invs if i is not None]
    if not invs or user_allowed_due_chalan(user):
        return {}
    apprs = {a.inv_id_id: a for a in due_chalan_approval.objects.filter(inv_id__in=[i.inv_id for i in invs])
             .select_related('requested_by')}
    cand = []
    for inv in invs:
        appr = apprs.get(inv.inv_id)
        if appr is not None and appr.is_approved:
            continue
        branch = getattr(inv, 'branch_id', None)
        by_branch = blocks_due_chalan(branch) and after_start(inv, branch)
        open_req = appr is not None and appr.is_requested
        if by_branch or open_req:
            cand.append(inv)
    if not cand:
        return {}
    dues = invoice_dues([i.inv_id for i in cand])
    out = {}
    for inv in cand:
        due = dues.get(inv.inv_id, (0, 0, 0))[2]
        if due <= 0:
            continue
        appr = apprs.get(inv.inv_id)
        req = bool(appr is not None and appr.is_requested)
        by = appr.requested_by if req else None
        out[inv.inv_id] = dict(
            due=due, requested=req,
            requested_on=timezone.localtime(appr.requested_on).strftime('%d-%m-%Y %I:%M %p') if req and appr.requested_on else '',
            requested_by=((by.get_full_name() or by.username) if by else ''),
            note=(appr.remarks or '') if req else '',
        )
    return out
