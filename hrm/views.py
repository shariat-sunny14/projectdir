from django.db import models
from collections import defaultdict, OrderedDict
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum, Count
from django.http import JsonResponse
from django.views.decorators.http import require_GET
import datetime
from decimal import Decimal, ROUND_HALF_UP
from django.utils import timezone
from .models import SALARY_TYPE_CHOICES, PaymentMethod
from organizations.models import branchslist, organizationlst
from .models import employeelst, employeesalary, MONTH_CHOICES
from .forms import EmployeeForm, SalaryForm, SalaryFilterForm, EmployeeFilterForm
# LoanTransaction lives in the loan_management app
from loan_management.models import LoanTransaction, LoanType
# cash_on_hands lives in the bank_statement app
from bank_statement.models import cash_on_hands
from django.contrib.auth import get_user_model
User = get_user_model()

TWO_PLACES = Decimal('0.01')


def _ajax_form(view):
    """Salary add / edit saved from the page by AJAX (no reload): the normal view runs as before, and its result is
    turned into JSON -> {success, message, redirect} or {success: False, message, errors: {field: [messages]}}."""
    from functools import wraps

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.method != 'POST' or request.headers.get('x-requested-with') != 'XMLHttpRequest':
            return view(request, *args, **kwargs)
        response = view(request, *args, **kwargs)
        msgs = list(messages.get_messages(request))   # read here, so they are not shown again on the next page
        ok_msgs = [str(m) for m in msgs if 'error' not in (m.tags or '')]
        err_msgs = [str(m) for m in msgs if 'error' in (m.tags or '')]
        if response.status_code in (301, 302):
            return JsonResponse({'success': True, 'message': ' '.join(ok_msgs) or 'Saved successfully.',
                                 'redirect': response.url})
        form = getattr(request, '_ajax_form', None)
        errors = {}
        if form is not None and form.is_bound:
            for field, errs in form.errors.items():
                label = form.fields[field].label if field in form.fields else ''
                errors[field] = [('%s: %s' % (label, e)) if label and field != '__all__' else str(e) for e in errs]
        text = ' '.join(err_msgs)
        if errors and (not text or text == 'Please fix the errors below.'):
            first = [e for v in errors.values() for e in v][:3]
            text = 'Please fix the errors below. ' + ' | '.join(first)
        return JsonResponse({'success': False, 'message': text or 'Could not save. Please check the form.', 'errors': errors})
    return wrapped


# ─── EMPLOYEE VIEWS (UNCHANGED) ───────────────────────────────────────────────

def _with_user_scope(request):
    """Filter data for a list / report page: opened without an Organization in the URL (first open), the logged in user's
    own Organization and Branch are selected; the user can still pick All or another one (then org_id is in the URL)."""
    if 'org_id' in request.GET:
        return request.GET or None
    data = request.GET.copy()
    org = getattr(request.user, 'org_id', None)
    br = getattr(request.user, 'branch_id', None)
    if org:
        data['org_id'] = str(org)
        if br and branchslist.objects.filter(branch_id=br, org_id=org, is_active=True).exists():
            data['branch_id'] = str(br)
    return data or None


@login_required
def employee_list(request):
    form = EmployeeFilterForm(_with_user_scope(request), user=request.user)
    employees = employeelst.objects.select_related('org_id', 'branch_id').all()

    # ── non-superuser হলে base queryset-ও org অনুযায়ী সীমিত করা ──
    if not request.user.is_superuser and getattr(request.user, 'org_id', None) is not None:
        employees = employees.filter(org_id=request.user.org_id)

    if form.is_valid():
        if form.cleaned_data.get('org_id'):
            employees = employees.filter(org_id=form.cleaned_data['org_id'])
        if form.cleaned_data.get('branch_id'):
            employees = employees.filter(branch_id=form.cleaned_data['branch_id'])
        if form.cleaned_data.get('search'):
            q = form.cleaned_data['search']
            employees = employees.filter(
                Q(first_name__icontains=q) | Q(last_name__icontains=q) |
                Q(emp_code__icontains=q) | Q(designation__icontains=q) |
                Q(department__icontains=q) | Q(phone__icontains=q)
            )
        if form.cleaned_data.get('is_active') != '':
            is_active = form.cleaned_data.get('is_active') == 'True'
            employees = employees.filter(is_active=is_active)

    total_active = employees.filter(is_active=True).count()
    total_inactive = employees.filter(is_active=False).count()

    context = {
        'employees': employees,
        'form': form,
        'total': employees.count(),
        'total_active': total_active,
        'total_inactive': total_inactive,
        'page_title': 'Employee List',
    }
    return render(request, 'hrm/employee_list.html', context)


@login_required
def employee_add(request):
    if request.method == 'POST':
        form = EmployeeForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            emp = form.save(commit=False)
            emp.ss_creator = request.user
            emp.ss_modifier = request.user
            emp.save()
            messages.success(request, f'Employee "{emp.full_name}" successfully added.')
            return redirect('hrm:employee_list')
        else:
            messages.error(request, 'Please fix the errors below.')
    else:
        form = EmployeeForm(user=request.user)

    context = {
        'form': form,
        'page_title': 'Add Employee',
        'action': 'Add',
    }
    return render(request, 'hrm/employee_form.html', context)


@login_required
def employee_edit(request, pk):
    employee = get_object_or_404(employeelst, pk=pk)
    if request.method == 'POST':
        form = EmployeeForm(request.POST, request.FILES, instance=employee, user=request.user)
        if form.is_valid():
            emp = form.save(commit=False)
            emp.ss_modifier = request.user
            emp.save()
            messages.success(request, f'Employee "{emp.full_name}" successfully updated.')
            return redirect('hrm:employee_list')
        else:
            messages.error(request, 'Please fix the errors below.')
    else:
        form = EmployeeForm(instance=employee, user=request.user)

    context = {
        'form': form,
        'employee': employee,
        'page_title': f'Edit Employee — {employee.full_name}',
        'action': 'Update',
    }
    return render(request, 'hrm/employee_form.html', context)


@login_required
def employee_delete(request, pk):
    employee = get_object_or_404(employeelst, pk=pk)
    if request.method == 'POST':
        name = employee.full_name
        # Soft delete — just mark inactive, or hard delete
        # Check if employee has salary records
        if employeesalary.objects.filter(emp_id=employee).exists():
            employee.is_active = False
            employee.ss_modifier = request.user
            employee.save()
            messages.warning(request, f'Employee "{name}" has salary records. Marked as Inactive instead of deleting.')
        else:
            employee.delete()
            messages.success(request, f'Employee "{name}" deleted successfully.')
        return redirect('hrm:employee_list')
    context = {
        'employee': employee,
        'page_title': 'Delete Employee',
    }
    return render(request, 'hrm/employee_confirm_delete.html', context)


@login_required
def employee_detail(request, pk):
    employee = get_object_or_404(employeelst, pk=pk)

    now = timezone.now()

    # GET params
    year_param  = request.GET.get('salary_year')
    month_param = request.GET.get('salary_month')

    selected_year  = int(year_param) if year_param else None
    selected_month = int(month_param) if month_param else None
    selected_type  = request.GET.get('salary_type', '')

    salaries = employeesalary.objects.filter(
        emp_id=employee
    ).order_by('-salary_year', '-salary_month', '-salary_id')

    # Apply filters only if value exists
    if selected_year:
        salaries = salaries.filter(salary_year=selected_year)

    if selected_month:
        salaries = salaries.filter(salary_month=selected_month)

    if selected_type:
        salaries = salaries.filter(salary_type=selected_type)

    total_paid = salaries.aggregate(
        total=Sum('net_salary')
    )['total'] or 0

    # Year list
    all_years = (
        employeesalary.objects
        .filter(emp_id=employee)
        .values_list('salary_year', flat=True)
        .distinct()
        .order_by('-salary_year')
    )

    context = {
        'employee': employee,
        'salaries': salaries,
        'total_paid': total_paid,
        'page_title': f'Employee Profile — {employee.full_name}',

        'selected_year': selected_year,
        'selected_month': selected_month,
        'selected_type': selected_type,

        'all_years': all_years,
        'current_year': now.year,
        'current_month': now.month,

        'salary_type_choices': SALARY_TYPE_CHOICES,
    }

    return render(request, 'hrm/employee_detail.html', context)

# ===============================================================================
# ===============================================================================
# ─── SALARY VIEWS ─────────────────────────────────────────────────────────────
# ===============================================================================
# ===============================================================================

# ══════════════════════════════════════════════════════════════════════════════
#  SALARY LIST — now with Basic / Paid(period) / Due(period) info (Req #5)
# ══════════════════════════════════════════════════════════════════════════════
@login_required
def salary_list(request):
    form = SalaryFilterForm(_with_user_scope(request), user=request.user)
    salaries = employeesalary.objects.select_related('org_id', 'branch_id', 'emp_id').all()

    if not request.user.is_superuser and getattr(request.user, 'org_id', None) is not None:
        salaries = salaries.filter(org_id=request.user.org_id)

    if form.is_valid():
        if form.cleaned_data.get('org_id'):
            salaries = salaries.filter(org_id=form.cleaned_data['org_id'])
        if form.cleaned_data.get('branch_id'):
            salaries = salaries.filter(branch_id=form.cleaned_data['branch_id'])
        if form.cleaned_data.get('emp_id'):
            salaries = salaries.filter(emp_id=form.cleaned_data['emp_id'])
        if form.cleaned_data.get('salary_year'):
            salaries = salaries.filter(salary_year=int(form.cleaned_data['salary_year']))
        if form.cleaned_data.get('salary_month'):
            salaries = salaries.filter(salary_month=int(form.cleaned_data['salary_month']))

    totals = salaries.aggregate(
        total_gross=Sum('gross_salary'),
        total_deduction=Sum('total_deduction'),
        total_net=Sum('net_salary'),
        count=Count('salary_id'),
    )

    # ── Basic-salary Paid / Due lookup, independent of the current filters ──
    paid_rows = (
        employeesalary.objects
        .filter(is_active=True)
        .exclude(salary_type='advance')
        .values('emp_id', 'salary_year', 'salary_month')
        .annotate(paid=Sum('gross_salary'))
    )
    paid_lookup = {
        (row['emp_id'], row['salary_year'], row['salary_month']): float(row['paid'] or 0)
        for row in paid_rows
    }

    salaries_list = list(salaries)
    for s in salaries_list:
        key = (s.emp_id_id, s.salary_year, s.salary_month)
        basic_cap = float(s.emp_id.basic_salary or 0) if s.emp_id else 0.0
        paid = paid_lookup.get(key, 0.0)
        s.period_basic_cap = basic_cap
        s.period_paid = paid
        s.period_due = max(basic_cap - paid, 0.0)

    context = {
        'salaries': salaries_list,
        'form': form,
        'totals': totals,
        'page_title': 'Salary List',
        'month_choices': dict(MONTH_CHOICES),
    }
    return render(request, 'hrm/salary_list.html', context)


# ─── Helper: next month ────────────────────────────────────────────────────────
def _next_month(year, month):
    if month == 12:
        return year + 1, 1
    return year, month + 1


def _split_amount(original_value, installment, total_gross):
    """
    FIX: the previous implementation ignored `installment`/`total_gross`
    entirely and hard-coded 0 for every field except 'basic_amount' — so any
    house_rent / medical_allowance / transport_allowance / other_allowance
    the user entered was silently discarded as soon as an advance needed to
    be split into installments.

    Now it proportionally scales the original entered value by the ratio
    installment/total_gross, so the first installment keeps a fair share of
    each component instead of losing it.
    """
    original_value = Decimal(str(original_value or 0))
    total_gross = Decimal(str(total_gross or 0))
    installment = Decimal(str(installment or 0))
    if total_gross <= 0 or original_value <= 0:
        return Decimal('0.00')
    ratio = installment / total_gross
    return (original_value * ratio).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


# ══════════════════════════════════════════════════════════════════════════════
#  CASH-ON-HAND SYNC
#  Keeps `bank_statement.cash_on_hands.on_hand_cash` in lockstep with any
#  employeesalary row whose payment_mode is PaymentMethod.CASH.
#
#  Rules implemented:
#   1) CREATE with payment_mode = CASH        -> on_hand_cash MINUS net_salary
#   2) DELETE of a row that was CASH           -> on_hand_cash PLUS  net_salary
#   3) UPDATE:
#        a) was NOT cash, now IS cash          -> MINUS full new net_salary
#        b) was cash, now NOT cash             -> PLUS  the old net_salary back
#        c) was cash, still cash, new > old    -> MINUS (new - old)
#        d) was cash, still cash, new < old    -> PLUS  (old - new)
#        e) was cash, still cash, new == old   -> no change
#
#  FIX: all amounts below are now kept as Decimal end-to-end instead of being
#  coerced through float(), which risked binary floating-point rounding drift
#  on repeated cash-on-hand adjustments (a real concern for a money balance).
#
#  UPDATE (this change): the branch used for the cash_on_hands row is now the
#  salary's `payment_branch_id` (which is set to the authenticated user's
#  branch_id at save time — see salary_add / salary_edit / _create_advance_installments
#  below) instead of the salary's `branch_id`. `org_id` is left untouched —
#  it still comes from the salary's org_id, exactly as before.
# ══════════════════════════════════════════════════════════════════════════════

def _get_cash_on_hand(org_id, branch_id, for_update=False):
    """
    Fetch TODAY's cash_on_hands row for this org/branch (cash_on_hands is
    date-wise: one row per date holding that day's net cash movement),
    creating one with 0 if none exists yet. Uses select_for_update() when
    called inside a transaction.atomic() block to avoid race conditions
    from concurrent salary saves.
    """
    today = timezone.localdate()
    qs = cash_on_hands.objects.filter(org_id=org_id, branch_id=branch_id, cash_date=today)
    if for_update:
        qs = qs.select_for_update()
    obj = qs.order_by('-on_cash_id').first()
    if obj is None:
        obj = cash_on_hands(org_id_id=org_id, branch_id_id=branch_id, cash_date=today, on_hand_cash=0)   # FK ids (plain ids were refused)
        obj.save()
        if for_update:
            # re-fetch with lock so subsequent updates in this same
            # transaction are consistent
            obj = cash_on_hands.objects.select_for_update().get(pk=obj.pk)
    return obj


def _adjust_cash_on_hand(org_id, branch_id, delta):
    """
    Adds `delta` (Decimal/float/int, positive or negative) to on_hand_cash
    for the given org/branch. No-op if delta is 0/None.
    Must be called from within a transaction.atomic() block by the caller
    (all call-sites below already wrap this).
    """
    delta = Decimal(str(delta or 0))
    if delta == 0:
        return
    cash_obj = _get_cash_on_hand(org_id, branch_id, for_update=True)
    current = Decimal(str(cash_obj.on_hand_cash or 0))
    cash_obj.on_hand_cash = current + delta
    cash_obj.save(update_fields=['on_hand_cash'])


def _is_cash(payment_mode):
    if payment_mode is None:
        return False
    return int(payment_mode) == int(PaymentMethod.CASH)


def _sync_cash_on_hand_for_create(salary):
    """
    Rule (1): new salary row saved with payment_mode = CASH -> deduct.

    CHANGED: branch is now `salary.payment_branch_id_id` (the authenticated
    user's branch at the time the salary was saved) instead of
    `salary.branch_id_id`.
    """
    if _is_cash(salary.payment_mode):
        _adjust_cash_on_hand(
            salary.org_id_id, salary.payment_branch_id_id, -Decimal(str(salary.net_salary or 0))
        )


def _sync_cash_on_hand_for_delete(salary):
    """
    Rule (2): deleting a row that was CASH -> restore (add back).

    CHANGED: branch is now `salary.payment_branch_id_id` instead of
    `salary.branch_id_id`.
    """
    if _is_cash(salary.payment_mode):
        _adjust_cash_on_hand(
            salary.org_id_id, salary.payment_branch_id_id, Decimal(str(salary.net_salary or 0))
        )


def _release_loan_deduction_for_salary(salary, user):
    """
    Before a salary row can be deleted, any LoanTransaction rows that
    reference it via `salary_deduc` (on_delete=PROTECT) must be unlinked —
    otherwise Django raises ProtectedError and the delete fails with a 500.
    """
    linked = LoanTransaction.objects.filter(salary_deduc=salary)
    for lt in linked:
        lt.is_active = False
        lt.salary_deduc = None
        lt.ss_modifier = user
        lt.save(update_fields=['is_active', 'salary_deduc', 'ss_modifier', 'ss_modified_on'])


def _sync_cash_on_hand_for_update(old_payment_mode, old_net_salary,
                                   old_org_id, old_payment_branch_id, new_salary):
    """
    Rule (3): handles all four transition cases described above.
    `new_salary` is the already-saved instance (its .net_salary,
    .payment_mode, .org_id_id, .payment_branch_id_id reflect the NEW state).
    `old_*` args must be captured by the caller BEFORE the instance was
    mutated/saved.

    CHANGED: parameter `old_branch_id` renamed to `old_payment_branch_id`,
    and every branch reference below now uses `payment_branch_id_id`
    instead of `branch_id_id` (both for the old and the new state).
    """
    was_cash = _is_cash(old_payment_mode)
    is_cash  = _is_cash(new_salary.payment_mode)

    old_net_salary = Decimal(str(old_net_salary or 0))
    new_net_salary = Decimal(str(new_salary.net_salary or 0))

    if not was_cash and is_cash:
        # (a) switched INTO cash -> deduct the full new value
        _adjust_cash_on_hand(
            new_salary.org_id_id, new_salary.payment_branch_id_id, -new_net_salary
        )

    elif was_cash and not is_cash:
        # (b) switched OUT of cash -> restore the old value that was
        # previously deducted (use the OLD org/payment-branch, in case they changed)
        _adjust_cash_on_hand(old_org_id, old_payment_branch_id, old_net_salary)

    elif was_cash and is_cash:
        # (c) & (d) still cash -> adjust only by the difference.
        # If payment_branch_id changed between old and new (e.g. a different
        # user edited it), reverse the old branch's deduction fully and
        # apply the new branch's deduction fully, instead of a plain diff,
        # so each branch's cash balance stays correct.
        if old_payment_branch_id != new_salary.payment_branch_id_id or old_org_id != new_salary.org_id_id:
            _adjust_cash_on_hand(old_org_id, old_payment_branch_id, old_net_salary)
            _adjust_cash_on_hand(new_salary.org_id_id, new_salary.payment_branch_id_id, -new_net_salary)
        else:
            diff = new_net_salary - old_net_salary
            if diff != 0:
                _adjust_cash_on_hand(
                    new_salary.org_id_id, new_salary.payment_branch_id_id, -diff
                )
    # else: was not cash and still not cash -> no cash impact at all


# ─── Helper: create advance installment records ────────────────────────────────
def _create_advance_installments(form_data, total_gross, emp_basic, user):
    remaining = Decimal(str(total_gross))
    emp_basic  = Decimal(str(emp_basic))
    year  = int(form_data['salary_year'])
    month = int(form_data['salary_month'])
    count = 0

    # FIX: capture the originally entered breakdown ONCE, before the loop,
    # so each call to _split_amount scales from the true original values
    # (previously the buggy helper never referenced these values at all).
    orig_house_rent          = form_data.get('house_rent', Decimal('0'))
    orig_medical_allowance   = form_data.get('medical_allowance', Decimal('0'))
    orig_transport_allowance = form_data.get('transport_allowance', Decimal('0'))
    orig_other_allowance     = form_data.get('other_allowance', Decimal('0'))

    # NEW: the authenticated user's branch_id -> saved into payment_branch_id
    # for every installment row created below.
    user_branch_id = getattr(user, 'branch_id', None)

    while remaining > Decimal('0.00'):
        installment = min(remaining, emp_basic)

        if count == 0:
            house_rent          = _split_amount(orig_house_rent, installment, total_gross)
            medical_allowance   = _split_amount(orig_medical_allowance, installment, total_gross)
            transport_allowance = _split_amount(orig_transport_allowance, installment, total_gross)
            other_allowance     = _split_amount(orig_other_allowance, installment, total_gross)
            # basic_amount takes whatever remains of the installment after
            # the scaled allowance components, so the installment total
            # still equals `installment` exactly.
            basic_amount = installment - (house_rent + medical_allowance + transport_allowance + other_allowance)
        else:
            house_rent = medical_allowance = transport_allowance = other_allowance = Decimal('0')
            basic_amount = installment

        sal = employeesalary(
            org_id        = form_data.get('org_id'),
            branch_id     = form_data.get('branch_id'),
            # NEW: payment_branch_id = authenticated user's branch_id
            payment_branch_id_id = user_branch_id,
            emp_id        = form_data.get('emp_id'),
            salary_year   = year,
            salary_month  = month,
            salary_type   = 'advance',
            payment_mode  = form_data.get('payment_mode'),
            bank_id       = form_data.get('_bank'),
            mb_account_id = form_data.get('_mb'),
            payment_date  = form_data.get('payment_date'),
            remarks       = form_data.get('remarks'),
            basic_amount         = basic_amount,
            house_rent           = house_rent,
            medical_allowance    = medical_allowance,
            transport_allowance  = transport_allowance,
            other_allowance      = other_allowance,
            income_tax      = form_data.get('income_tax',     Decimal('0')) if count == 0 else Decimal('0'),
            provident_fund  = form_data.get('provident_fund', Decimal('0')) if count == 0 else Decimal('0'),
            other_deduction = form_data.get('other_deduction',Decimal('0')) if count == 0 else Decimal('0'),
            ss_creator  = user,
            ss_modifier = user,
        )
        with transaction.atomic():
            sal.save()
            # Each installment is its own salary row -> Rule (1) applies to
            # every single installment created here.
            _sync_cash_on_hand_for_create(sal)

        remaining -= installment
        year, month = _next_month(year, month)
        count += 1

    return count


# ══════════════════════════════════════════════════════════════════════════════
#  LOAN DEDUCTION SYNC (Req #1 / #3)
# ══════════════════════════════════════════════════════════════════════════════
def _sync_loan_deduction(salary, loan_deduction_amount, loan_ref_id, user, session):
    loan_deduction_amount = loan_deduction_amount or Decimal('0')

    existing = LoanTransaction.objects.filter(
        salary_deduc=salary, loan_type=LoanType.SALARY_DEDUCTION, is_active=True
    ).first()

    # ── Case 1: amount is 0/empty → deactivate any existing linked deduction ──
    if loan_deduction_amount <= 0:
        if existing:
            existing.is_active = False
            existing.ss_modifier = user
            existing.save(update_fields=['is_active', 'ss_modifier', 'ss_modified_on'])
        return

    # ── Case 2: amount > 0 → a loan must be selected ─────────────────────────
    if not loan_ref_id:
        raise ValueError("লোন ডিডাকশন এন্ট্রি করতে হলে অবশ্যই একটি Loan সিলেক্ট করতে হবে।")

    loan_ref = LoanTransaction.objects.filter(
        pk=loan_ref_id, loan_type=LoanType.LOAN_DISBURSEMENT
    ).first()
    if not loan_ref:
        raise ValueError("সিলেক্ট করা Loan টি খুঁজে পাওয়া যায়নি।")

    # ── Case 2a: same loan already linked → just update the amount ──────────
    if existing and existing.loan_ref_id == loan_ref.pk:
        outstanding_excl_this = loan_ref.outstanding_balance + existing.amount
        if loan_deduction_amount > outstanding_excl_this:
            raise ValueError(
                f"Loan Deduction সর্বোচ্চ ৳{outstanding_excl_this} এর বেশি হতে পারবে না।"
            )
        existing.amount = loan_deduction_amount
        existing.transaction_date = salary.payment_date
        existing.payment_method = salary.payment_mode
        existing.ss_modifier = user

        # ------------------------------------------------------------
        # NEW (Requirement #1): edit হওয়ার সময়ও authenticate user এর
        # branch_id দিয়ে payment_branch_id রিফ্রেশ করা হচ্ছে — যে user
        # এখন salary সেভ/আপডেট করছে, cash box সেই branch এরই হবে।
        # ------------------------------------------------------------
        if user is not None and getattr(user, "branch_id", None) is not None:
            existing.payment_branch_id_id = user.branch_id

        existing.save()
        return

    # ── Case 2b: new loan (or first-time) → deactivate old, create new ──────
    if existing:
        existing.is_active = False
        existing.ss_modifier = user
        existing.save(update_fields=['is_active', 'ss_modifier', 'ss_modified_on'])

    create_salary_deduction_transaction(
        employee=salary.emp_id,
        salary=salary,
        amount=loan_deduction_amount,
        transaction_date=salary.payment_date,
        loan_ref=loan_ref,
        user=user,
        session=session,
        remarks=f"Auto deduction from salary #{salary.pk} ({salary.month_name} {salary.salary_year})",
        org_id=salary.org_id,
        branch_id=salary.branch_id,
        payment_mode=salary.payment_mode,
    )


def create_salary_deduction_transaction(
    *, employee, salary, amount, transaction_date,
    loan_ref, user=None, session=None, remarks=None,
    org_id=None, branch_id=None, payment_mode=None,
):
    """Creates the LoanTransaction (SALARY_DEDUCTION) row."""
    with transaction.atomic():
        loan_ref = LoanTransaction.objects.select_for_update().get(
            pk=loan_ref.pk, loan_type=LoanType.LOAN_DISBURSEMENT
        )
        outstanding = loan_ref.outstanding_balance

        if outstanding <= 0:
            raise ValueError("এই Loan টি ইতিমধ্যে সম্পূর্ণ পরিশোধ হয়ে গেছে।")
        if amount > outstanding:
            raise ValueError(f"Amount সর্বোচ্চ {outstanding} এর বেশি হতে পারবে না।")

        # ------------------------------------------------------------
        # NEW (Requirement #1): payment_branch_id = authenticate user
        # এর branch_id। user না থাকলে (যেমন কোনো background/cron job
        # থেকে কল হলে) None-ই থাকবে — signals.py এর
        # _effective_cash_branch_id() তখন branch_id তে fallback করবে,
        # তাই crash করবে না।
        # ------------------------------------------------------------
        payment_branch_id = getattr(user, "branch_id", None) if user is not None else None

        return LoanTransaction.objects.create(
            org_id=org_id or getattr(employee, "org_id_id", None) or loan_ref.org_id_id,
            branch_id=branch_id or getattr(employee, "branch_id_id", None) or loan_ref.branch_id_id,
            payment_branch_id_id=payment_branch_id,
            employee=employee,
            salary_deduc=salary,
            loan_ref=loan_ref,
            payment_method=payment_mode or getattr(salary, 'payment_mode', None),
            loan_type=LoanType.SALARY_DEDUCTION,
            amount=amount,
            transaction_date=transaction_date,
            remarks=remarks,
            ss_creator=user,
            ss_created_session=session,
        )


# ══════════════════════════════════════════════════════════════════════════════
#  SALARY ADD VIEW
# ══════════════════════════════════════════════════════════════════════════════
@login_required
@_ajax_form
def salary_add(request):
    if request.method == 'POST':
        form = SalaryForm(request.POST, user=request.user)
        request._ajax_form = form
        if form.is_valid():
            cd = form.cleaned_data

            salary_type = cd.get('salary_type', 'monthly')
            emp         = cd.get('emp_id')
            emp_basic   = Decimal(str(emp.basic_salary or 0)) if emp else Decimal('0')

            basic_amount        = cd.get('basic_amount',        Decimal('0')) or Decimal('0')
            house_rent          = cd.get('house_rent',          Decimal('0')) or Decimal('0')
            medical_allowance   = cd.get('medical_allowance',   Decimal('0')) or Decimal('0')
            transport_allowance = cd.get('transport_allowance', Decimal('0')) or Decimal('0')
            other_allowance     = cd.get('other_allowance',     Decimal('0')) or Decimal('0')

            gross = basic_amount + house_rent + medical_allowance + transport_allowance + other_allowance

            # ─── ADVANCE: may need to split across multiple months ──────────────
            if salary_type == 'advance' and emp_basic > 0 and gross > emp_basic:

                count = _create_advance_installments(cd, gross, emp_basic, request.user)
                messages.success(
                    request,
                    f'Advance of ৳{gross:,.2f} split into {count} installment(s) '
                    f'(৳{emp_basic:,.2f}/month) and saved successfully.'
                )

            else:
                # ─── Server-side cap guard: bonus is excluded from this check ──
                # FIX: the read-then-write cap check is now performed INSIDE
                # the same atomic block as the insert, with select_for_update()
                # locking the employee's existing rows for this period. That
                # closes the previous TOCTOU race where two concurrent
                # requests could each read "not over cap yet" and both save,
                # pushing the period total past the employee's basic salary.
                try:
                    with transaction.atomic():
                        if salary_type not in ('advance',) and emp_basic > 0:
                            year  = cd.get('salary_year')
                            month = cd.get('salary_month')

                            already_paid = employeesalary.objects.select_for_update().filter(
                                emp_id=emp,
                                salary_year=year,
                                salary_month=month,
                                is_active=True,
                            ).exclude(salary_type='advance').aggregate(
                                total=models.Sum('gross_salary')
                            )['total'] or Decimal('0')

                            if already_paid + gross > emp_basic:
                                raise ValueError(
                                    f'Cannot save: total salary for this period would be '
                                    f'৳{already_paid + gross:,.2f}, exceeding basic salary '
                                    f'৳{emp_basic:,.2f} by ৳{(already_paid + gross) - emp_basic:,.2f}.'
                                )

                        salary = form.save(commit=False)
                        salary.ss_creator  = request.user
                        salary.ss_modifier = request.user
                        # NEW: payment_branch_id = authenticated user's branch_id
                        salary.payment_branch_id_id = getattr(request.user, 'branch_id', None)
                        salary.save()

                        loan_deduction = cd.get('loan_deduction') or Decimal('0')
                        loan_ref_id    = cd.get('loan_ref') or None
                        if loan_deduction and loan_deduction > 0:
                            _sync_loan_deduction(
                                salary, loan_deduction, loan_ref_id,
                                request.user, request.session.session_key,
                            )

                        # Rule (1): CASH payment on create -> deduct net_salary
                        _sync_cash_on_hand_for_create(salary)
                except ValueError as e:
                    messages.error(request, str(e))
                    context = {'form': form, 'page_title': 'Add Salary', 'action': 'Save'}
                    return render(request, 'hrm/salary_form.html', context)

                messages.success(
                    request,
                    f'Salary entry for {salary.emp_id.full_name} '
                    f'({salary.month_name} {salary.salary_year}) saved successfully.'
                )

            if 'save_and_add' in request.POST:
                return redirect('hrm:salary_add')
            return redirect('hrm:salary_list')

        else:
            messages.error(request, 'Please fix the errors below.')

    else:
        form = SalaryForm(user=request.user, initial={
            'salary_year':  datetime.date.today().year,
            'salary_month': datetime.date.today().month,
            'payment_date': datetime.date.today(),
        })

    context = {
        'form':       form,
        'page_title': 'Add Salary',
        'action':     'Save',
    }
    return render(request, 'hrm/salary_form.html', context)


# ══════════════════════════════════════════════════════════════════════════════
#  SALARY EDIT VIEW
# ══════════════════════════════════════════════════════════════════════════════
@login_required
@_ajax_form
def salary_edit(request, pk):
    salary = get_object_or_404(employeesalary, pk=pk)

    if request.method == 'POST':
        old_payment_mode      = salary.payment_mode
        old_net_salary        = salary.net_salary
        old_org_id            = salary.org_id_id
        # CHANGED: was old_branch_id = salary.branch_id_id
        # We now track payment_branch_id (the branch that was previously
        # credited/debited in cash_on_hands), not the salary's branch_id.
        old_payment_branch_id = salary.payment_branch_id_id

        form = SalaryForm(request.POST, instance=salary, user=request.user)
        request._ajax_form = form
        if form.is_valid():
            cd          = form.cleaned_data
            emp         = cd.get('emp_id')
            emp_basic   = Decimal(str(emp.basic_salary or 0)) if emp else Decimal('0')
            salary_type = cd.get('salary_type', 'monthly')

            basic_amount        = cd.get('basic_amount',        Decimal('0')) or Decimal('0')
            house_rent          = cd.get('house_rent',          Decimal('0')) or Decimal('0')
            medical_allowance   = cd.get('medical_allowance',   Decimal('0')) or Decimal('0')
            transport_allowance = cd.get('transport_allowance', Decimal('0')) or Decimal('0')
            other_allowance     = cd.get('other_allowance',     Decimal('0')) or Decimal('0')

            gross = basic_amount + house_rent + medical_allowance + transport_allowance + other_allowance

            try:
                # FIX: same TOCTOU fix as salary_add — cap check now happens
                # inside the atomic block with select_for_update() locking.
                with transaction.atomic():
                    if salary_type not in ('advance',) and emp_basic > 0:
                        year  = cd.get('salary_year')
                        month = cd.get('salary_month')
                        already_paid = employeesalary.objects.select_for_update().filter(
                            emp_id=emp,
                            salary_year=year,
                            salary_month=month,
                            is_active=True,
                        ).exclude(salary_type='advance').exclude(pk=pk).aggregate(
                            total=models.Sum('gross_salary')
                        )['total'] or Decimal('0')

                        if already_paid + gross > emp_basic:
                            raise ValueError(
                                f'Cannot save: total salary for this period would be '
                                f'৳{already_paid + gross:,.2f}, exceeding basic salary '
                                f'৳{emp_basic:,.2f}.'
                            )

                    sal = form.save(commit=False)
                    sal.ss_modifier = request.user
                    # NEW: payment_branch_id is re-stamped with the branch of
                    # whichever authenticated user is performing THIS edit.
                    sal.payment_branch_id_id = getattr(request.user, 'branch_id', None)
                    sal.save()

                    loan_deduction = cd.get('loan_deduction') or Decimal('0')
                    loan_ref_id    = cd.get('loan_ref') or None
                    _sync_loan_deduction(
                        sal, loan_deduction, loan_ref_id,
                        request.user, request.session.session_key,
                    )

                    # Rule (3): full CASH transition logic on update
                    _sync_cash_on_hand_for_update(
                        old_payment_mode=old_payment_mode,
                        old_net_salary=old_net_salary,
                        old_org_id=old_org_id,
                        old_payment_branch_id=old_payment_branch_id,
                        new_salary=sal,
                    )
            except ValueError as e:
                messages.error(request, str(e))
                context = {
                    'form': form, 'salary': salary,
                    'page_title': 'Edit Salary', 'action': 'Update',
                }
                return render(request, 'hrm/salary_form.html', context)

            messages.success(request, 'Salary entry updated successfully.')
            return redirect('hrm:salary_list')
        else:
            messages.error(request, 'Please fix the errors below.')

    else:
        form = SalaryForm(instance=salary, user=request.user)
        form.initial['pay_account'] = salary.bank_id_id or salary.mb_account_id_id or ''
        existing_loan = LoanTransaction.objects.filter(
            salary_deduc=salary, loan_type=LoanType.SALARY_DEDUCTION, is_active=True
        ).first()
        if existing_loan:
            form.initial['loan_ref'] = existing_loan.loan_ref_id

    context = {
        'form':       form,
        'salary':     salary,
        'page_title': 'Edit Salary',
        'action':     'Update',
    }
    return render(request, 'hrm/salary_form.html', context)


# ══════════════════════════════════════════════════════════════════════════════
#  AJAX: Employee basic salary info  (unchanged)
# ══════════════════════════════════════════════════════════════════════════════
@login_required
def ajax_employee_salary(request):
    emp_id = request.GET.get('emp_id')
    try:
        emp = employeelst.objects.select_related('org_id', 'branch_id').get(pk=emp_id, is_active=True)
        return JsonResponse({
            'basic_salary': float(emp.basic_salary or 0),
            'full_name':    emp.full_name,
            'emp_code':     emp.emp_code or '',
            # NEW: needed so the Salary form can auto-select Organisation/Branch
            'org_id':       emp.org_id_id,
            'org_name':     str(emp.org_id) if emp.org_id_id else '',
            'branch_id':    emp.branch_id_id,
            'branch_name':  str(emp.branch_id) if emp.branch_id_id else '',
        })
    except employeelst.DoesNotExist:
        return JsonResponse({
            'basic_salary': 0, 'full_name': '', 'emp_code': '',
            'org_id': None, 'org_name': '', 'branch_id': None, 'branch_name': '',
        })


# ══════════════════════════════════════════════════════════════════════════════
#  AJAX: Employee's active/outstanding loans (Req #1 / #3)
# ══════════════════════════════════════════════════════════════════════════════
@login_required
@require_GET
def get_employee_active_loans(request):
    emp_id     = request.GET.get('emp_id')
    include_id = request.GET.get('include_id')  # always include this loan (edit mode)

    loans = (
        LoanTransaction.objects
        .filter(employee_id=emp_id, loan_type=LoanType.LOAN_DISBURSEMENT, is_active=True)
        .order_by('-transaction_date')
    )

    data = []
    for loan in loans:
        outstanding = loan.outstanding_balance or Decimal('0')
        if outstanding > 0 or str(loan.pk) == str(include_id):
            data.append({
                'loan_trans_id': loan.loan_trans_id,
                'amount':        float(loan.amount),
                'outstanding':   float(outstanding),
                'transaction_date': loan.transaction_date.strftime('%d %b %Y') if loan.transaction_date else '',
                'label': f"Loan #{loan.loan_trans_id} — Outstanding ৳{outstanding:,.2f} (of ৳{loan.amount:,.2f})",
            })

    return JsonResponse({'loans': data})


# ══════════════════════════════════════════════════════════════════════════════
#  AJAX: Already-paid gross for emp + year + month  (unchanged)
# ══════════════════════════════════════════════════════════════════════════════
@login_required
def ajax_salary_check(request):
    from django.db import models as db_models

    emp_id     = request.GET.get('emp_id')
    year       = request.GET.get('salary_year')
    month      = request.GET.get('salary_month')
    exclude_pk = request.GET.get('exclude_pk')

    qs = employeesalary.objects.filter(
        emp_id=emp_id,
        salary_year=year,
        salary_month=month,
        is_active=True,
    ).exclude(salary_type='advance')

    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)

    total = qs.aggregate(total=db_models.Sum('gross_salary'))['total'] or 0
    return JsonResponse({'total_gross': float(total)})


@login_required
def salary_delete(request, pk):
    salary = get_object_or_404(employeesalary, pk=pk)
    if request.method == 'POST':
        with transaction.atomic():
            _sync_cash_on_hand_for_delete(salary)
            _release_loan_deduction_for_salary(salary, request.user)
            salary.delete()
        messages.success(request, 'Salary entry deleted.')
        return redirect('hrm:salary_list')
    context = {
        'salary': salary,
        'page_title': 'Delete Salary Entry',
    }
    return render(request, 'hrm/salary_confirm_delete.html', context)


# ══════════════════════════════════════════════════════════════════════════════
#  SALARY REPORT — now grouped by employee → period, with Basic/Paid/Due (Req #6)
# ══════════════════════════════════════════════════════════════════════════════
@login_required
def salary_report(request):
    form        = SalaryFilterForm(_with_user_scope(request), user=request.user)   # user's org / branch selected on first open
    has_filter  = bool(request.GET and any(request.GET.values()))
    report_data = []
    totals      = {
        'total_gross':     0,
        'total_bonus':     0,
        'total_deduction': 0,
        'total_net':       0,
        'total_entries':   0,
    }

    if has_filter and form.is_valid():
        cd = form.cleaned_data

        qs = (
            employeesalary.objects
            .filter(is_active=True)
            .select_related('emp_id', 'org_id', 'branch_id')
            .order_by('emp_id', 'salary_year', 'salary_month', 'salary_id')
        )

        # ── NEW: non-superuser হলে শুরুতেই নিজের org-এ সীমাবদ্ধ করা ──
        # এটা 'org_id' filter dropdown এর উপর নির্ভর করে না — dropdown এ
        # কিছু select না করলেও, বা কেউ URL manipulate করে অন্য org_id পাঠালেও,
        # non-superuser কখনোই নিজের org ছাড়া অন্য org এর ডেটা দেখতে পারবে না।
        if not request.user.is_superuser and getattr(request.user, 'org_id', None) is not None:
            qs = qs.filter(org_id=request.user.org_id)
        elif not request.user.is_superuser:
            # non-superuser এর কোনো org assigned নেই -> কোনো ডেটা দেখানো যাবে না
            qs = qs.none()

        # ── এরপর ইউজারের filter form থেকে আসা filter গুলো প্রয়োগ হচ্ছে ──
        if cd.get('org_id'):
            qs = qs.filter(org_id=cd['org_id'])
        if cd.get('branch_id'):
            qs = qs.filter(branch_id=cd['branch_id'])
        if cd.get('emp_id'):
            qs = qs.filter(emp_id=cd['emp_id'])
        if cd.get('salary_year'):
            qs = qs.filter(salary_year=int(cd['salary_year']))
        if cd.get('salary_month'):
            qs = qs.filter(salary_month=int(cd['salary_month']))

        qs = qs.distinct()

        grouped = defaultdict(lambda: {
            'employee':        None,
            'periods':         OrderedDict(),
            'total_gross':     0,
            'total_bonus':     0,
            'total_deduction': 0,
            'total_net':       0,
            'count':           0,
        })

        for salary in qs:
            emp_pk = salary.emp_id_id
            grp    = grouped[emp_pk]

            if grp['employee'] is None:
                grp['employee'] = salary.emp_id

            pkey = (salary.salary_year, salary.salary_month)
            if pkey not in grp['periods']:
                grp['periods'][pkey] = {
                    'year':       salary.salary_year,
                    'month':      salary.salary_month,
                    'month_name': salary.month_name,
                    'entries':    [],
                    'paid':       0.0,
                    'basic_cap':  float(grp['employee'].basic_salary or 0) if grp['employee'] else 0.0,
                }
            period = grp['periods'][pkey]
            period['entries'].append(salary)
            if salary.salary_type != 'advance':
                period['paid'] += float(salary.gross_salary or 0)

            grp['total_gross']     += float(salary.gross_salary    or 0)
            grp['total_bonus']     += float(salary.bonus           or 0)
            grp['total_deduction'] += float(salary.total_deduction or 0)
            grp['total_net']       += float(salary.net_salary      or 0)
            grp['count']           += 1

        for grp in grouped.values():
            period_list = []
            for period in grp['periods'].values():
                period['due'] = max(period['basic_cap'] - period['paid'], 0.0)
                period_list.append(period)
            grp['periods'] = period_list

        report_data = list(grouped.values())

        agg = qs.aggregate(
            total_gross     = Sum('gross_salary'),
            total_bonus     = Sum('bonus'),
            total_deduction = Sum('total_deduction'),
            total_net       = Sum('net_salary'),
            total_entries   = Count('salary_id'),
        )
        totals = {
            'total_gross':     float(agg['total_gross']     or 0),
            'total_bonus':     float(agg['total_bonus']     or 0),
            'total_deduction': float(agg['total_deduction'] or 0),
            'total_net':       float(agg['total_net']       or 0),
            'total_entries':   agg['total_entries']         or 0,
        }

    context = {
        'form':          form,
        'has_filter':    has_filter,
        'report_data':   report_data,
        'totals':        totals,
        'page_title':    'Salary Report',
        'month_choices': dict(MONTH_CHOICES),
    }
    return render(request, 'hrm/salary_report.html', context)


# ─── AJAX HELPERS (unchanged) ──────────────────────────────────────────────────

@require_GET
def get_branches_by_org(request):
    org_id = request.GET.get('org_id')
    branches = branchslist.objects.filter(org_id=org_id, is_active=True).values('branch_id', 'branch_name')
    return JsonResponse({'branches': list(branches)})


@require_GET
def get_employees_by_branch(request):
    org_id    = request.GET.get('org_id')
    branch_id = request.GET.get('branch_id')

    employees = employeelst.objects.filter(is_active=True)
    if org_id:
        employees = employees.filter(org_id=org_id)
    if branch_id:
        employees = employees.filter(branch_id=branch_id)

    employees = employees.values('emp_id', 'first_name', 'last_name', 'emp_code')
    data = [{'emp_id': e['emp_id'], 'name': f"{e['first_name']} {e['last_name']} [{e['emp_code']}]"} for e in employees]
    return JsonResponse({'employees': data})


@require_GET
def get_employee_salary_info(request):
    emp_id = request.GET.get('emp_id')
    try:
        emp = employeelst.objects.get(pk=emp_id)
        return JsonResponse({'basic_salary': float(emp.basic_salary or 0)})
    except employeelst.DoesNotExist:
        return JsonResponse({'basic_salary': 0})