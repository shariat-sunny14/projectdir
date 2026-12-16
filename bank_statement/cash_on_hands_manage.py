import logging
from django.db import transaction, IntegrityError
from django.db.models import F
from django.core.exceptions import ValidationError
from django.utils import timezone
from bank_statement.models import cash_on_hands

logger = logging.getLogger(__name__)


# ---------- Custom Exceptions ----------
class InsufficientCashError(ValidationError):
    """Raised when subtract amount exceeds available cash on hand (only if allow_negative=False)."""
    pass


class InvalidAmountError(ValidationError):
    """Raised when amount is zero or negative."""
    pass


# ---------- Internal Helper (DRY) ----------
def _get_locked_cash_obj(org_id, branch_id):
    """
    org_id + branch_id + AJKER date er cash_on_hands row lock kore return kore (cash_on_hands ekhon date-wise).
    Row na thakle IntegrityError-safe way te create kore.
    """
    today = timezone.localdate()
    try:
        with transaction.atomic():
            cash_obj, created = cash_on_hands.objects.select_for_update().get_or_create(
                org_id=org_id,
                branch_id=branch_id,
                cash_date=today,
                defaults={'on_hand_cash': 0}
            )
    except IntegrityError:
        logger.warning(
            f"IntegrityError on get_or_create for org={org_id}, branch={branch_id}. Retrying fetch."
        )
        cash_obj = cash_on_hands.objects.select_for_update().get(
            org_id=org_id,
            branch_id=branch_id,
            cash_date=today,
        )
    return cash_obj


def cash_on_hand_balance(org_id, branch_id, upto=None):
    """Total cash on hand of the org/branch = SUM of every date row (up to `upto` if given)."""
    return cash_on_hands.objects.balance(org_id, branch_id, upto=upto)


def cash_on_hand_range_total(org_id, branch_id, date_from, date_to=None):
    """SUM of on_hand_cash for a date range."""
    return cash_on_hands.objects.range_total(org_id, branch_id, date_from, date_to)


# ---------- Public Functions ----------
def add_cash_on_hand(org_id, branch_id, amount) -> "cash_on_hands":
    """
    Cash on hand e amount যোগ (add) korar jonno.
    """
    if amount is None or amount <= 0:
        raise InvalidAmountError("Amount must be a positive number for add operation.")

    with transaction.atomic():
        cash_obj = _get_locked_cash_obj(org_id, branch_id)

        cash_on_hands.objects.filter(pk=cash_obj.pk).update(
            on_hand_cash=F('on_hand_cash') + amount
        )

        cash_obj.refresh_from_db()

        logger.info(
            f"[CASH ADD] org={org_id}, branch={branch_id}, date={cash_obj.cash_date}, amount={amount}, "
            f"day_total={cash_obj.on_hand_cash}, new_balance={cash_on_hand_balance(org_id, branch_id)}"
        )

    return cash_obj


def subtract_cash_on_hand(org_id, branch_id, amount, allow_negative: bool = True) -> "cash_on_hands":
    """
    Cash on hand theke amount বিয়োগ (subtract) korar jonno.

    - allow_negative=True (default) -> balance negative hote parbe, kono restriction thakbe na.
    - allow_negative=False -> purono moto balance check hobe, insufficient hole error uthbe.
    """
    if amount is None or amount <= 0:
        raise InvalidAmountError("Amount must be a positive number for subtract operation.")

    with transaction.atomic():
        cash_obj = _get_locked_cash_obj(org_id, branch_id)
        available = cash_on_hand_balance(org_id, branch_id)   # all dates together, not only today's row

        if not allow_negative and available < amount:
            logger.warning(
                f"[CASH SUBTRACT FAILED] org={org_id}, branch={branch_id}, "
                f"requested={amount}, available={available}"
            )
            raise InsufficientCashError(
                f"Insufficient cash on hand. Available: {available}, Requested: {amount}"
            )

        cash_on_hands.objects.filter(pk=cash_obj.pk).update(
            on_hand_cash=F('on_hand_cash') - amount
        )

        cash_obj.refresh_from_db()
        new_balance = cash_on_hand_balance(org_id, branch_id)

        if new_balance < 0:
            logger.info(
                f"[CASH SUBTRACT - NEGATIVE BALANCE] org={org_id}, branch={branch_id}, "
                f"amount={amount}, new_balance={new_balance}"
            )
        else:
            logger.info(
                f"[CASH SUBTRACT] org={org_id}, branch={branch_id}, date={cash_obj.cash_date}, amount={amount}, "
                f"day_total={cash_obj.on_hand_cash}, new_balance={new_balance}"
            )

    return cash_obj