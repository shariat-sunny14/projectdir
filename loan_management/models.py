from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from hrm.models import employeelst, employeesalary
from organizations.models import branchslist, organizationlst


# ==========================
# Loan Type
# ==========================
class LoanType(models.IntegerChoices):
    LOAN_DISBURSEMENT = 1, "Loan Disbursement"
    LOAN_REPAYMENT = 2, "Loan Repayment"
    SALARY_DEDUCTION = 3, "Salary Deduction"


# ==========================
# Payment Method
# ==========================
class PaymentMethod(models.IntegerChoices):
    CASH = 1, "Cash"
    CHEQUE = 2, "Cheque"
    DEBIT_CARD = 3, "Debit Card"
    CREDIT_CARD = 4, "Credit Card"
    BKASH = 5, "Bkash"
    NAGAD = 6, "Nagad"
    UPAY = 7, "Upay"
    UCASH = 8, "UCash"
    BANK_DEPOSIT = 9, "Bank Deposit"


class LoanTransaction(models.Model):
    # Let Django handle PK generation natively — do NOT override this in save().
    loan_trans_id = models.BigAutoField(primary_key=True, editable=False)
    org_id = models.ForeignKey(organizationlst, null=True, blank=True, related_name='org_id2loan', on_delete=models.DO_NOTHING)
    branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='branch_id2loan', on_delete=models.DO_NOTHING)
    payment_branch_id = models.ForeignKey(branchslist, null=True, blank=True, related_name='payment_branch_id2loan', on_delete=models.DO_NOTHING)
    cash_point_ref = models.BigIntegerField(null=True, blank=True, editable=False, db_index=True)  # Accounts > Cash Points (fa_cash_point.id)
    # Employee / Person
    employee = models.ForeignKey(
        employeelst,
        db_column="emp_id",
        on_delete=models.PROTECT,  # don't allow deleting an employee with loan history
        related_name="employee2loan",
    )
    salary_deduc = models.ForeignKey(
        employeesalary,
        db_column="salary_id", null=True, blank=True,
        on_delete=models.PROTECT,
        related_name="salary_deduc2loan",
    )

    # ------------------------------------------------------------------
    # NEW: self-FK. For a LOAN_REPAYMENT / SALARY_DEDUCTION row, this
    # points back to the LOAN_DISBURSEMENT row it is paying off. This is
    # what lets us compute "how much of loan_trans_id X has been repaid"
    # and block further repayment once it's fully settled (Requirement #2).
    # ------------------------------------------------------------------
    loan_ref = models.ForeignKey(
        'self',
        null=True, blank=True,
        on_delete=models.PROTECT,
        related_name='repayments',
        db_column='loan_ref_id',
        help_text=(
            "Only used on LOAN_REPAYMENT / SALARY_DEDUCTION rows: the "
            "LOAN_DISBURSEMENT row that this transaction is paying off."
        ),
    )

    # Transaction Information
    loan_type = models.PositiveSmallIntegerField(
        choices=LoanType.choices, default=LoanType.LOAN_DISBURSEMENT
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    transaction_date = models.DateField()
    payment_method = models.PositiveSmallIntegerField(
        choices=PaymentMethod.choices, null=True, blank=True
    )
    reference_no = models.CharField(max_length=100, null=True, blank=True)
    # bank / mobile banking account (Banks Setup) the money went out of / came into (Cheque / Card / Bank Deposit / Bkash ...)
    bank_id = models.ForeignKey('bank_setup.bank_lists', null=True, blank=True, related_name='bank_id2loan', on_delete=models.DO_NOTHING)
    mb_account_id = models.ForeignKey('bank_setup.mobile_bank_accounts', null=True, blank=True, related_name='mb_account2loan', on_delete=models.DO_NOTHING)
    remarks = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    # Audit fields
    ss_creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="ss_creator2loan",
        on_delete=models.SET_NULL,
        editable=False,
    )
    ss_created_on = models.DateTimeField(auto_now_add=True)
    # NOTE: Django's request.session.session_key is a string token
    # (e.g. "fezt6gpb4xuci403e5rujcj4z30tatat"), not a number — unlike the
    # numeric session counters hand-rolled in hrm.models. So these two
    # fields must be CharField, not BigIntegerField.
    ss_created_session = models.CharField(max_length=100, null=True, blank=True, editable=False)

    ss_modifier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="ss_modifier2loan",
        on_delete=models.SET_NULL,
    )
    ss_modified_on = models.DateTimeField(auto_now=True)
    ss_modified_session = models.CharField(max_length=100, null=True, blank=True, editable=False)

    class Meta:
        db_table = "loan_transaction"
        ordering = ["-transaction_date", "-loan_trans_id"]
        indexes = [
            models.Index(fields=["employee"]),
            models.Index(fields=["transaction_date"]),
            models.Index(fields=["loan_type"]),
        ]
        verbose_name = "Loan Transaction"
        verbose_name_plural = "Loan Transactions"

    def __str__(self):
        return f"{self.employee} - {self.get_loan_type_display()} - {self.amount}"

    # ------------------------------------------------------------------
    # Helper properties — only meaningful on a LOAN_DISBURSEMENT row.
    # ------------------------------------------------------------------
    @property
    def total_repaid(self):
        """Sum of all active LOAN_REPAYMENT + SALARY_DEDUCTION rows linked to this loan."""
        return self.repayments.filter(is_active=True).aggregate(
            s=Sum('amount')
        )['s'] or 0

    @property
    def outstanding_balance(self):
        if self.loan_type != LoanType.LOAN_DISBURSEMENT:
            return None
        return self.amount - self.total_repaid

    @property
    def is_fully_repaid(self):
        balance = self.outstanding_balance
        return balance is not None and balance <= 0