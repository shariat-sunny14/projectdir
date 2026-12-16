from collections import defaultdict
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum, Q
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from hrm.models import employeelst
from hrm.forms import get_org_queryset
from organizations.models import organizationlst, branchslist
from .forms import LoanDisbursementForm, LoanRepaymentForm
from .models import LoanTransaction, LoanType, PaymentMethod


# ==========================================================
# Helpers
# ==========================================================
def _outstanding_balance(disbursement, exclude_pk=None):
    qs = disbursement.repayments.filter(is_active=True)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    repaid = qs.aggregate(s=Sum("amount"))["s"] or 0
    return disbursement.amount - repaid


def _serialize_row(obj):
    is_disbursement = obj.loan_type == LoanType.LOAN_DISBURSEMENT
    outstanding = _outstanding_balance(obj) if is_disbursement else None

    return {
        "id": obj.pk,
        "org_id": obj.org_id_id,
        "org_name": obj.org_id.org_name if obj.org_id_id else "",
        "branch_id": obj.branch_id_id,
        "branch_name": obj.branch_id.branch_name if obj.branch_id_id else "",
        # ── NEW: কোন branch এর user এন্ট্রি দিয়েছে (cash box owner) — audit/UI এর জন্য ──
        "payment_branch_id": obj.payment_branch_id_id,
        "payment_branch_name": obj.payment_branch_id.branch_name if obj.payment_branch_id_id else "",
        "employee_id": obj.employee_id,
        "employee_name": str(obj.employee),
        "loan_type": obj.loan_type,
        "loan_type_display": obj.get_loan_type_display(),
        "loan_ref_id": obj.loan_ref_id,
        "amount": str(obj.amount),
        "transaction_date": obj.transaction_date.strftime("%Y-%m-%d"),
        "payment_method": obj.payment_method,
        "payment_method_display": obj.get_payment_method_display() if obj.payment_method else "",
        "reference_no": obj.reference_no or "",
        "pay_account": obj.bank_id_id or obj.mb_account_id_id or "",
        "remarks": obj.remarks or "",
        "is_active": obj.is_active,
        "outstanding_balance": str(outstanding) if outstanding is not None else None,
        "is_fully_repaid": (outstanding is not None and outstanding <= 0),
        "can_edit": obj.loan_type != LoanType.SALARY_DEDUCTION,
        "can_delete": (
            obj.loan_type == LoanType.LOAN_REPAYMENT
            or (is_disbursement and obj.total_repaid == 0)
        ),
    }


def _restrict_org_qs(qs, user, field="org_id"):
    """
    non-superuser হলে queryset-কে user এর org-এ সীমাবদ্ধ করা।
    org assigned না থাকলে খালি queryset রিটার্ন করা (data leak ঠেকাতে)।
    """
    if getattr(user, "is_superuser", False):
        return qs
    if getattr(user, "org_id", None) is not None:
        return qs.filter(**{field: user.org_id})
    return qs.none()


def _user_org_id(user):
    """superuser না হলে user এর org_id, নাহলে None (কোনো restriction নেই)।"""
    if getattr(user, "is_superuser", False):
        return None
    return getattr(user, "org_id", None)


# ==========================================================
# Pages
# ==========================================================
@login_required
def loan_list(request):
    context = {
        "payment_methods": PaymentMethod.choices,
        "loan_types": LoanType.choices,
        # ── NEW: org dropdown-ও user অনুযায়ী সীমিত ──
        "organizations": get_org_queryset(request.user).order_by("org_name"),
    }
    try:
        from finance_accounts.cashdesk import cp_field_ctx
        context.update(cp_field_ctx(request, "LOAN"))
    except Exception:
        pass
    return render(request, "loan_management/loan_list.html", context)


@login_required
def loan_report(request):
    return render(request, "loan_management/loan_report.html")


# ==========================================================
# AJAX: Organization -> Branch cascading dropdown
# ==========================================================
@login_required
@require_GET
def organizations_list(request):
    # ── NEW: user অনুযায়ী org list সীমিত ──
    orgs = get_org_queryset(request.user).order_by("org_name")
    data = [{"id": o.pk, "text": o.org_name or f"Organization #{o.pk}"} for o in orgs]
    return JsonResponse({"success": True, "data": data})


@login_required
@require_GET
def branches_by_org(request, org_id):
    # ── NEW: non-superuser অন্য org-এর branch চাইলেও ব্লক করা ──
    user_org_id = _user_org_id(request.user)
    if user_org_id is not None and str(user_org_id) != str(org_id):
        return JsonResponse({"success": True, "data": []})

    branches = branchslist.objects.filter(org_id=org_id, is_active=True).order_by("branch_name")
    data = [{"id": b.pk, "text": b.branch_name or f"Branch #{b.pk}"} for b in branches]
    return JsonResponse({"success": True, "data": data})


# ==========================================================
# AJAX: List / table data
# ==========================================================
@login_required
@require_GET
def loan_data_list(request):
    qs = LoanTransaction.objects.select_related("employee", "org_id", "branch_id").filter(is_active=True).all()

    # ── NEW: non-superuser শুধু নিজের org-এর transaction দেখতে পাবে ──
    qs = _restrict_org_qs(qs, request.user)

    employee_id = request.GET.get("employee_id")
    org_id = request.GET.get("org_id")
    branch_id = request.GET.get("branch_id")
    loan_type = request.GET.get("loan_type")
    search = request.GET.get("q")
    date_from = request.GET.get("date_from")
    date_to = request.GET.get("date_to")

    if employee_id:
        qs = qs.filter(employee_id=employee_id)
    if org_id:
        qs = qs.filter(org_id=org_id)
    if branch_id:
        qs = qs.filter(branch_id=branch_id)
    if loan_type:
        qs = qs.filter(loan_type=loan_type)
    if date_from:
        qs = qs.filter(transaction_date__gte=date_from)
    if date_to:
        qs = qs.filter(transaction_date__lte=date_to)
    if search:
        qs = qs.filter(
            Q(reference_no__icontains=search)
            | Q(remarks__icontains=search)
        )

    data = [_serialize_row(obj) for obj in qs[:500]]
    return JsonResponse({"success": True, "data": data})


@login_required
@require_GET
def loan_detail(request, pk):
    qs = LoanTransaction.objects.select_related(
        "employee", "org_id", "branch_id"
    ).filter(is_active=True)
    # ── NEW: non-superuser অন্য org-এর row direct pk দিয়েও দেখতে পারবে না ──
    qs = _restrict_org_qs(qs, request.user)

    obj = get_object_or_404(qs, pk=pk)
    return JsonResponse({"success": True, "data": _serialize_row(obj)})


# ==========================================================
# AJAX: Employee search (typeahead).
# ==========================================================
@login_required
@require_GET
def employee_search(request):
    q = request.GET.get("q", "").strip()
    qs = employeelst.objects.filter(is_active=True).select_related("org_id", "branch_id")

    # ── NEW: non-superuser শুধু নিজের org-এর employee সার্চ করতে পারবে ──
    qs = _restrict_org_qs(qs, request.user)

    if q:
        qs = qs.filter(
            Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(emp_code__icontains=q)
        )
    results = [
        {
            "id": emp.pk,
            "text": f"{emp.full_name} [{emp.emp_code}]",
            "org_id": emp.org_id_id,
            "org_name": emp.org_id.org_name if emp.org_id_id else "",
            "branch_id": emp.branch_id_id,
            "branch_name": emp.branch_id.branch_name if emp.branch_id_id else "",
        }
        for emp in qs[:20]
    ]
    return JsonResponse({"success": True, "results": results})


# ==========================================================
# AJAX: Open (not-fully-repaid) loans for an employee.
# ==========================================================
@login_required
@require_GET
def employee_open_loans(request, emp_id):
    disbursements = LoanTransaction.objects.filter(
        employee_id=emp_id,
        loan_type=LoanType.LOAN_DISBURSEMENT,
        is_active=True,
    )
    # ── NEW: non-superuser শুধু নিজের org-এর loan দেখতে পারবে ──
    disbursements = _restrict_org_qs(disbursements, request.user)

    data = []
    for d in disbursements:
        balance = _outstanding_balance(d)
        if balance > 0:
            data.append({
                "id": d.pk,
                "label": f"Loan #{d.pk} — {d.transaction_date} — Amount: {d.amount} — বাকি: {balance}",
                "amount": str(d.amount),
                "outstanding_balance": str(balance),
                "org_id": d.org_id_id,
                "branch_id": d.branch_id_id,
            })
    return JsonResponse({"success": True, "data": data})


# ==========================================================
# AJAX: Create — Loan Disbursement
# ==========================================================
@login_required
@require_POST
def loan_disbursement_create(request):
    # ── NEW: user পাস করা হচ্ছে ──
    form = LoanDisbursementForm(request.POST, user=request.user)
    if form.is_valid():
        obj = form.save(user=request.user, session=request.session.session_key)
        return JsonResponse({
            "success": True,
            "message": "Loan Disbursement সফলভাবে সংরক্ষণ হয়েছে।",
            "data": _serialize_row(obj),
        })
    return JsonResponse({"success": False, "errors": form.errors}, status=400)


# ==========================================================
# AJAX: Create — Loan Repayment (manual, SALARY_DEDUCTION নয়)
# ==========================================================
@login_required
@require_POST
@transaction.atomic
def loan_repayment_create(request):
    loan_ref_id = request.POST.get("loan_ref")
    if loan_ref_id:
        locked_qs = LoanTransaction.objects.select_for_update().filter(pk=loan_ref_id)
        # ── NEW: non-superuser অন্য org-এর loan_ref দিয়ে repayment তৈরি করতে না পারা ──
        locked_qs = _restrict_org_qs(locked_qs, request.user)
        if not locked_qs.exists():
            return JsonResponse(
                {"success": False, "errors": {"loan_ref": ["সিলেক্ট করা Loan টি খুঁজে পাওয়া যায়নি।"]}},
                status=400,
            )

    form = LoanRepaymentForm(request.POST, user=request.user)
    if form.is_valid():
        obj = form.save(user=request.user, session=request.session.session_key)
        return JsonResponse({
            "success": True,
            "message": "Loan Repayment সফলভাবে সংরক্ষণ হয়েছে।",
            "data": _serialize_row(obj),
        })
    return JsonResponse({"success": False, "errors": form.errors}, status=400)


# ==========================================================
# AJAX: Update (Edit) — handles both Disbursement & Repayment.
# ==========================================================
@login_required
@require_POST
@transaction.atomic
def loan_update(request, pk):
    qs = LoanTransaction.objects.select_for_update()
    # ── NEW: non-superuser অন্য org-এর row edit করতে না পারা ──
    qs = _restrict_org_qs(qs, request.user)
    obj = get_object_or_404(qs, pk=pk)

    if obj.loan_type == LoanType.SALARY_DEDUCTION:
        return JsonResponse({
            "success": False,
            "message": "Salary Deduction row Salary মডিউল ছাড়া এখান থেকে edit করা যাবে না।",
        }, status=400)

    if obj.loan_type == LoanType.LOAN_DISBURSEMENT:
        form = LoanDisbursementForm(request.POST, instance=obj, user=request.user)
    else:
        form = LoanRepaymentForm(request.POST, instance=obj, user=request.user)

    if form.is_valid():
        obj = form.save(user=request.user, session=request.session.session_key)
        return JsonResponse({
            "success": True,
            "message": "সফলভাবে Update হয়েছে।",
            "data": _serialize_row(obj),
        })
    return JsonResponse({"success": False, "errors": form.errors}, status=400)


# ==========================================================
# AJAX: Delete
# ==========================================================
@login_required
@require_POST
@transaction.atomic
def loan_delete(request, pk):
    qs = LoanTransaction.objects.select_for_update()
    # ── NEW: non-superuser অন্য org-এর row delete করতে না পারা ──
    qs = _restrict_org_qs(qs, request.user)
    obj = get_object_or_404(qs, pk=pk)

    if obj.loan_type == LoanType.SALARY_DEDUCTION:
        return JsonResponse({
            "success": False,
            "message": "Salary Deduction row Salary মডিউল ছাড়া এখান থেকে delete করা যাবে না।",
        }, status=400)

    if obj.loan_type == LoanType.LOAN_DISBURSEMENT and obj.total_repaid > 0:
        return JsonResponse({
            "success": False,
            "message": "এই Loan এর বিপরীতে ইতিমধ্যে Repayment জমা হয়েছে, তাই delete করা যাবে না। "
                       "আগে সংশ্লিষ্ট Repayment গুলো delete করুন।",
        }, status=400)

    obj.delete()
    return JsonResponse({"success": True, "message": "সফলভাবে Delete হয়েছে।"})


# ==========================================================
# Requirement #4 — Employee-wise report
# ==========================================================
@login_required
@require_GET
def loan_report_data(request):
    employee_id = request.GET.get("employee_id")
    org_id = request.GET.get("org_id")
    branch_id = request.GET.get("branch_id")
    date_from = request.GET.get("date_from")
    date_to = request.GET.get("date_to")

    disbursements = LoanTransaction.objects.filter(
        loan_type=LoanType.LOAN_DISBURSEMENT, is_active=True
    ).select_related("employee")

    # ── NEW: non-superuser এর report শুধু নিজের org-এর ──
    disbursements = _restrict_org_qs(disbursements, request.user)

    if employee_id:
        disbursements = disbursements.filter(employee_id=employee_id)
    if org_id:
        disbursements = disbursements.filter(org_id=org_id)
    if branch_id:
        disbursements = disbursements.filter(branch_id=branch_id)
    if date_from:
        disbursements = disbursements.filter(transaction_date__gte=date_from)
    if date_to:
        disbursements = disbursements.filter(transaction_date__lte=date_to)

    summary = defaultdict(lambda: {
        "employee_id": None,
        "employee_name": "",
        "total_loan": Decimal("0"),
        "total_repaid": Decimal("0"),
        "loan_count": 0,
    })

    for d in disbursements:
        row = summary[d.employee_id]
        row["employee_id"] = d.employee_id
        row["employee_name"] = str(d.employee)
        row["total_loan"] += d.amount
        row["total_repaid"] += Decimal(d.total_repaid)
        row["loan_count"] += 1

    data = []
    for row in summary.values():
        outstanding = row["total_loan"] - row["total_repaid"]
        data.append({
            "employee_id": row["employee_id"],
            "employee_name": row["employee_name"],
            "loan_count": row["loan_count"],
            "total_loan": str(row["total_loan"]),
            "total_repaid": str(row["total_repaid"]),
            "outstanding": str(outstanding),
            "is_fully_repaid": outstanding <= 0,
        })

    data.sort(key=lambda r: r["employee_name"])
    return JsonResponse({"success": True, "data": data})


@login_required
@require_GET
def loan_employee_detail(request, emp_id):
    """Full transaction history (disbursements + repayments + salary
    deductions) for one employee — used for the drill-down/expand row
    on the report page."""
    emp_qs = employeelst.objects.all()
    # ── NEW: non-superuser অন্য org-এর employee এর history দেখতে না পারা ──
    emp_qs = _restrict_org_qs(emp_qs, request.user)
    emp = get_object_or_404(emp_qs, pk=emp_id)

    qs = LoanTransaction.objects.filter(
        employee_id=emp_id, is_active=True
    ).select_related("employee", "org_id", "branch_id").order_by("-transaction_date", "-loan_trans_id")
    qs = _restrict_org_qs(qs, request.user)

    data = [_serialize_row(obj) for obj in qs]
    return JsonResponse({
        "success": True,
        "employee_name": str(emp),
        "data": data,
    })