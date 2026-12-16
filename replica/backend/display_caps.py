"""
Replica: dekhanor jonno value cap. Database e kichu change hoy na.
"""
CARRYING_COST_CAP = 100


def cap_carrying_amt(amt):
    """carrying_cost_payments.c_cost_amt: 0 hole 0, 100 er beshi hole 100, kom hole ja ache tai."""
    try:
        v = float(amt or 0)
    except (TypeError, ValueError):
        return 0
    return CARRYING_COST_CAP if v > CARRYING_COST_CAP else v


# ---------------- invoice er buyer carrying cost (rent_others_exps, is_buyer) ----------------
# Bill er carrying cost (report e "C. Cost") o 100 er beshi dekhabe na. Ekta invoice er buyer row gulor
# plus (charge) jogfol 100 er beshi hole oi invoice er sob buyer row (ferot / minus row o) ek-i onupate
# chhoto kora hoy, jate charge thik 100 hoy ar ferot o onupate kome. 0 hole 0, 100 ba kom hole ja ache tai.

def buyer_carrying_factors(inv_ids):
    """{inv_id: factor} sudhu je invoice er buyer carrying charge 100 er beshi."""
    from collections import defaultdict
    from item_pos.models import rent_others_exps
    inv_ids = {i for i in inv_ids if i}
    if not inv_ids:
        return {}
    charged = defaultdict(float)
    for inv_id, amt in rent_others_exps.objects.filter(
            inv_id__in=inv_ids, is_buyer=True, other_exps_amt__gt=0).values_list('inv_id', 'other_exps_amt'):
        charged[inv_id] += float(amt or 0)
    return {inv_id: CARRYING_COST_CAP / c for inv_id, c in charged.items() if c > CARRYING_COST_CAP}


def cap_buyer_rows(rows):
    """rent_others_exps row gulo list hisebe, buyer row er other_exps_amt cap kora (memory te, save() hoy na)."""
    rows = list(rows)
    factors = buyer_carrying_factors(r.inv_id_id for r in rows if r.is_buyer)
    for r in rows:
        f = factors.get(r.inv_id_id) if r.is_buyer else None
        if f is not None:
            r.other_exps_amt = round(float(r.other_exps_amt or 0) * f, 2)
    return rows


def first_capped_row(qs):
    """qs.first() er moto, kintu buyer carrying cap kora."""
    rows = cap_buyer_rows(qs[:1])
    return rows[0] if rows else None


class InvoiceCostTotals:
    """buyer_total_cost.values('inv_id').annotate(total_cost=Sum(...)) er jaygay: .get(inv_id=x) -> {'total_cost': v}."""

    def __init__(self, rows):
        from collections import defaultdict
        self._totals = defaultdict(float)
        for r in cap_buyer_rows(rows):
            self._totals[r.inv_id_id] += float(r.other_exps_amt or 0)

    def get(self, inv_id=None):
        from django.core.exceptions import ObjectDoesNotExist
        key = getattr(inv_id, 'pk', inv_id)
        try:
            key = int(key)
        except (TypeError, ValueError):
            pass
        if key not in self._totals:
            raise ObjectDoesNotExist('no carrying cost')
        return {'inv_id': key, 'total_cost': self._totals[key]}
