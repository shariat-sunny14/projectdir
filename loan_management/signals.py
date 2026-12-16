"""
loan_management/signals.py

Cash-on-hand synchronization for LoanTransaction.

Rules implemented:

1. CREATE  + loan_type=LOAN_DISBURSEMENT + payment_method=CASH
      -> cash_on_hands.on_hand_cash  -=  amount   (cash goes OUT)

2. DELETE  + loan_type=LOAN_DISBURSEMENT + payment_method=CASH
      -> cash_on_hands.on_hand_cash  +=  amount   (reverse the OUT)

3. UPDATE (disbursement, cash-related) — computed as a diff of the OLD
   row's signed cash effect vs the NEW row's signed cash effect.

4. LOAN_REPAYMENT -> exact mirror of the above (cash IN instead of OUT).

------------------------------------------------------------------------
CHANGELOG (this revision — Requirement #2):
  cash_on_hands ledger এখন LoanTransaction.branch_id দিয়ে না, বরং
  payment_branch_id (যে ইউজার transaction টা process করেছে, তার branch)
  দিয়ে key হবে। অর্থাৎ কোন branch এর cash box থেকে টাকা বের/ঢুকলো সেটা
  নির্ধারণ হবে "কে এন্ট্রি দিলো" তার branch দিয়ে, employee/loan এর
  branch_id দিয়ে না।

  PRODUCTION SAFETY NOTE:
  এই ফিচার আসার আগে তৈরি হওয়া row গুলোর payment_branch_id column
  ফাঁকা (NULL) থাকতে পারে (কারণ আগে কোনো কোড path এটা সেট করতো না)।
  সরাসরি payment_branch_id ব্যবহার করলে সেই পুরনো row edit/delete হওয়ার
  সময় old cash effect ভুল (None) location থেকে reverse করার চেষ্টা হতো
  আর real cash_on_hands row (যেটা তখন branch_id দিয়ে তৈরি হয়েছিল)
  mismatch/stale থেকে যেতো।

  তাই `_effective_cash_branch_id()` helper দিয়ে fallback রাখা হলো:
      payment_branch_id থাকলে সেটা ব্যবহার হবে,
      না থাকলে (legacy row / কোনো creation path payment_branch_id সেট
      করেনি — যেমন salary deduction) branch_id এ fallback করবে।
  এতে পুরনো ডেটার সাথে backward-compatible থাকবে এবং নতুন সব entry তে
  Requirement #2 অনুযায়ী payment_branch_id ব্যবহার হবে (যেহেতু forms.py
  এখন সবসময় সেটা populate করে)।

  (ঐচ্ছিক কিন্তু recommended: নিচে দেওয়া data migration চালিয়ে পুরনো
  row গুলোর payment_branch_id = branch_id দিয়ে backfill করে দিলে এই
  fallback ভবিষ্যতে আর দরকার পড়বে না এবং reporting-ও সবজায়গায় সঠিক
  payment_branch_id দেখাবে।)
"""
from decimal import Decimal

from django.db import transaction
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver

from bank_statement.models import cash_on_hands

from .models import LoanTransaction, LoanType, PaymentMethod

ZERO = Decimal("0")


def _signed_effect(loan_type, payment_method, amount, is_active):
    """
    Cash impact of ONE row, in isolation, independent of any other row:
      LOAN_DISBURSEMENT + CASH -> negative (cash leaves)
      LOAN_REPAYMENT    + CASH -> positive (cash arrives)
      everything else           -> 0
    Inactive rows always have zero effect.
    """
    if not is_active or payment_method != PaymentMethod.CASH:
        return ZERO
    if loan_type == LoanType.LOAN_DISBURSEMENT:
        return -amount
    if loan_type == LoanType.LOAN_REPAYMENT:
        return amount
    return ZERO


def _effective_cash_branch_id(org_id, branch_id, payment_branch_id):
    """
    কোন branch এর cash box টাচ হবে সেটা ঠিক করে:
      1) payment_branch_id (যে user এন্ট্রি দিয়েছে তার branch) — preferred
      2) branch_id -> fallback, legacy row বা payment_branch_id সেট না
         হওয়া কোনো creation path (যেমন salary deduction) এর জন্য।
    org_id parameter এখানে ব্যবহার হচ্ছে না, শুধু signature consistency
    ও ভবিষ্যতে org-ভিত্তিক override লাগলে সহজ করার জন্য রাখা হলো।
    """
    return payment_branch_id if payment_branch_id is not None else branch_id


def _apply_delta(org_id, branch_id, delta):
    """Add `delta` to the cash_on_hands row for this org/branch (row-locked)."""
    if not delta or delta == ZERO:
        return
    if org_id is None or branch_id is None:
        # Can't attribute the movement to a specific branch's cash box —
        # skip rather than silently guessing. Change this if you want a
        # fallback/default row instead.
        return

    row, _ = cash_on_hands.objects.select_for_update().get_or_create(
        org_id_id=org_id, branch_id_id=branch_id,
    )
    current = Decimal(str(row.on_hand_cash or 0))
    row.on_hand_cash = float(current + delta)
    row.save(update_fields=["on_hand_cash"])


@receiver(pre_save, sender=LoanTransaction)
def _stash_old_cash_state(sender, instance, **kwargs):
    """
    Snapshot the row's state as it currently is IN THE DATABASE, before
    the caller's new values get written.

    This MUST run in pre_save: by the time post_save fires, `instance`
    already holds the NEW values (the form/view sets attributes on the
    same Python object before calling .save()). A fresh DB read here is
    the only way to see what the row looked like a moment ago.
    """
    if not instance.pk:
        instance._cash_old_state = None
        return
    try:
        old = LoanTransaction.objects.get(pk=instance.pk)
    except LoanTransaction.DoesNotExist:
        instance._cash_old_state = None
        return

    instance._cash_old_state = {
        "org_id": old.org_id_id,
        "branch_id": _effective_cash_branch_id(
            old.org_id_id, old.branch_id_id, old.payment_branch_id_id
        ),
        "effect": _signed_effect(
            old.loan_type, old.payment_method, old.amount, old.is_active
        ),
    }


@receiver(post_save, sender=LoanTransaction)
def _sync_cash_on_save(sender, instance, created, **kwargs):
    new_effect = _signed_effect(
        instance.loan_type, instance.payment_method, instance.amount,
        instance.is_active,
    )
    new_branch_id = _effective_cash_branch_id(
        instance.org_id_id, instance.branch_id_id, instance.payment_branch_id_id
    )
    old_state = getattr(instance, "_cash_old_state", None)

    with transaction.atomic():
        if not old_state:
            # CREATE: nothing to reverse, just apply the new effect.
            _apply_delta(instance.org_id_id, new_branch_id, new_effect)
            return

        same_row = (
            old_state["org_id"] == instance.org_id_id
            and old_state["branch_id"] == new_branch_id
        )
        if same_row:
            # Net the two effects into a single write on the one row.
            _apply_delta(
                instance.org_id_id, new_branch_id,
                new_effect - old_state["effect"],
            )
        else:
            # org/payment-branch changed: reverse the effect on the OLD
            # cash box, apply the new effect on the NEW cash box.
            _apply_delta(
                old_state["org_id"], old_state["branch_id"],
                -old_state["effect"],
            )
            _apply_delta(instance.org_id_id, new_branch_id, new_effect)


@receiver(post_delete, sender=LoanTransaction)
def _sync_cash_on_delete(sender, instance, **kwargs):
    effect = _signed_effect(
        instance.loan_type, instance.payment_method, instance.amount,
        instance.is_active,
    )
    branch_id = _effective_cash_branch_id(
        instance.org_id_id, instance.branch_id_id, instance.payment_branch_id_id
    )
    with transaction.atomic():
        _apply_delta(instance.org_id_id, branch_id, -effect)