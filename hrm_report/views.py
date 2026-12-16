"""
D:\3. new work\pharmacy board grocery billing\storeapp\hrm_report\views.py

Combined Employee Salary + Loan detail report.

FIX (this version) vs previous version:
  10) *** NEW FIX (this revision) ***
        Payment Mode (employeesalary.payment_mode) was captured on every
        salary transaction but never surfaced anywhere in this report, so
        there was no way to see HOW an employee was paid (Cash / Bkash /
        Bank Deposit / etc.) without opening the raw transaction record.

        Fix: every report row now carries a `payment_mode_display` value
        (the human-readable label via employeesalary.get_payment_mode_display(),
        which Django auto-generates for IntegerField(choices=...)):
          - Row has NO salary transaction at all (status = 'not_given')
            -> '' (nothing was ever paid, so there is no mode to show).
          - Row is a single, non-split transaction -> that transaction's
            own payment mode.
          - Row is one INSTALLMENT of a split/partial payment -> that
            installment's own payment mode.
          - Row is the synthetic "Month Total" subtotal row (multiple
            installments combined) -> the shared mode if every installment
            used the SAME mode, otherwise the literal string 'Multiple'
            (never silently picks just one and hides that the rest
            differed).
        Template: added a "Payment Mode" column between "Paid Basic" and
        "Gross Salary" in the table header, body rows, and colspans
        (empty-state row and grand-total footer row bumped 15 -> 16 cols).

  1) Organization visibility rule (unchanged):
       - is_super (or is_superuser) True  -> sees ALL organizations.
       - Otherwise -> sees ONLY their own organization, and org_id is
         auto-defaulted to it (see get_user_org_id() / is_super_user()
         below — adjust attribute names there if your User model names
         them differently).
  2) Cascading filters (unchanged):
       - Branch dropdown is scoped to the selected Organization.
       - Employee dropdown is scoped to the selected Branch.
       - If Branch = "All Branches" (empty), emp_id is force-cleared on
         the server side too, so the report always covers ALL employees
         in that case, even if a stale emp_id value slipped in via the
         URL. Employee dropdown itself is disabled in the template until
         a branch is chosen (see template).
  3) Printing only #report-area is handled in the template's print CSS
     (visibility-based technique so the base template's sidebar/nav is
     hidden too, not just elements inside this page).

  9) Due was being computed against the employee's CURRENT/live
       `employeelst.basic_salary`. That means if an employee's basic
       salary changes later (increment, promotion, correction), the Due
       figure on their OLD, already-closed salary rows changes too —
       even though nothing about those old, already-settled months
       actually changed. Re-running the report for a past month could
       start showing a "Due" amount that never actually existed at the
       time.

       Fix: `employeesalary` now has a new `actual_basic_salary` column
       (see models.py) that freezes the employee's basic_salary at the
       moment each salary row is first created. This report now uses
       that per-row SNAPSHOT for Due/Basic calculations wherever a
       salary row exists, instead of the live employeelst.basic_salary.
       Changing an employee's basic_salary today only affects: (a) NEW
       salary rows created from now on, and (b) months that still have
       NO salary row at all (there's nothing to snapshot, so the report
       has no choice but to fall back to the current basic_salary as
       its best estimate — those rows are flagged `is_estimated_basic`
       so the template can mark them).

       REQUIRES: the accompanying migration
       (0002_employeesalary_actual_basic_salary.py, or whatever you
       renumber it to) must be applied — it adds the column AND
       backfills existing rows with their employee's CURRENT
       basic_salary as a best-effort value (true historical values for
       rows created before this fix are not recoverable; see the
       migration file's docstring for details).

  8) When a Year was selected but Month was left as "All Months",
       the report only showed whatever employeesalary rows happened to
       already exist. If an employee only had, say, 3 salary rows out
       of the 12 months in that year, the other 9 months were silently
       skipped — they never appeared as rows at all, so their basic
       salary due for those 9 months never got added into Due / the
       grand totals. Net effect: "2026, All Months" massively
       under-reported total Due (and under-reported Paid/Given counts)
       because it wasn't really looking at all 12 months, only at
       whichever months happened to have a saved record.

       Fix: when a specific Year is selected and Month = All, the view
       now explicitly walks through ALL 12 months (1..12) for every
       employee. For each employee+month:
         - if a real salary row exists for that month -> show it with
           its real numbers (same as before),
         - if NO salary row exists for that month -> an explicit
           "No Salary Given" row is added for that month, with
           due_salary = master_basic, so that month's obligation is
           correctly counted.
       When a specific Month is also selected, behaviour is unchanged
       (single month checked, as before). When NO Year is selected at
       all, there's no fixed 12-month window to walk, so the view falls
       back to showing whatever rows exist (same as previous
       revisions) — tell me if you want a different rule here (e.g.
       based on each employee's joining_date).

       Also fixed a related bug: Loan Disbursed / Loan Repaid / Loan
       Outstanding are a per-employee LIFETIME balance, not a per-row
       figure, but the grand totals were adding that same balance on
       EVERY row for that employee. An employee with 12 monthly rows
       had their loan balance summed into the grand total 12 times.
       Loan figures are still shown on every row (informational), but
       are now added to grand_totals only ONCE per employee.

  7) Due was still wrong in a different scenario: when the FULL
       basic was actually paid but the row also had a legitimate
       deduction (tax, provident fund, loan deduction, etc.), Due was
       computed as `master_basic - net_salary`. Since net_salary
       already has that deduction subtracted out, the deduction amount
       itself was being double-counted as "still due" — e.g.
       Basic=25,000, Paid Basic=25,000 (fully paid), Deduction=3,000
       (legitimate withholding) -> net_salary=22,000 -> the old formula
       reported Due=3,000, even though the employee's basic was 100%
       paid; the 3,000 never belonged to the employee in the first
       place (it went to tax/PF/loan), so it must NOT show as
       outstanding salary owed to them.

       Due must compare the master basic ONLY against how much of the
       BASIC itself was actually disbursed on that row — deductions,
       allowances, and bonus are separate line items and must not leak
       into this comparison:
           due_salary = max(master_basic - sal.basic_amount, 0)
       (`sal.basic_amount` is exactly the "Paid Basic (This
       Transaction)" column already shown in the report.)
       - Basic=25,000, Paid Basic=20,000 (partial)         -> Due=5,000
       - Basic=25,000, Paid Basic=25,000, Deduction=3,000  -> Due=0
       This replaces the net_salary-based comparison introduced in the
       previous revision, which was closer but still wrong because it
       didn't separate "deduction" from "unpaid basic".

  6) Due calculation was WRONG: it treated `payment_date IS NOT NULL`
       as "fully paid -> due = 0", without checking whether the amount
       actually disbursed (net_salary) really covers the employee's
       master basic salary. So a PARTIAL payment that had a
       payment_date stamped on it (e.g. Basic=25,000 but only 20,000
       was actually paid/net_salary=20,000) was wrongly reported as
       "Paid" with Due = 0, when in reality 5,000 was still owed.

       Due is now computed purely by VALUE, not by whether a date is
       present:
           due_salary = max(master_basic - sal.net_salary, 0)
       i.e. "how much of the employee's fixed basic salary is still
       not covered by what was actually paid out on this salary row".
       - If net_salary >= master_basic  -> due_salary = 0, status = paid
       - If net_salary <  master_basic  -> due_salary = shortfall,
         status = due
       `payment_date` is no longer used to zero-out Due; it's kept on
       the model for other reporting/audit purposes but is NOT part of
       this calculation anymore.

       NOTE / ASSUMPTION: this compares the employee's master
       basic_salary against net_salary (which already nets out
       allowances, bonus and deductions on that row). If a single
       employee has MULTIPLE salary rows for the exact same
       year+month (e.g. two partial installments), this still computes
       due per-row against the full master basic, so it will NOT
       automatically sum installments together. If your data has that
       pattern, tell me and I will change this to aggregate net_salary
       per employee+period before computing due.

  5) The "Basic" column was pulling `employeesalary.basic_amount` —
       i.e. whatever amount was actually entered on that salary
       transaction row. When a PARTIAL salary is recorded (e.g. only
       part of the month's basic is disbursed and saved), that partial
       figure showed up in the "Basic" column too, which does not
       represent the employee's real/fixed basic salary and threw off
       the whole report (looked like the employee's basic salary itself
       had changed, and the numbers no longer reconciled).

       Basic must ALWAYS come from `employeelst.basic_salary` (the
       employee master record), never from the `employeesalary` row,
       regardless of whether the recorded salary for the period is
       full, partial, or missing entirely. This is now the single
       source of truth for the "Basic" column in every branch
       (has-salary-row and no-salary-row alike). `employeesalary`
       row data (basic_amount, gross_salary, net_salary, etc.) is still
       used as-is for the money-flow columns (Gross/Bonus/Deduction/
       Net/Due), since those reflect what was actually transacted —
       only the "Basic" column itself is redirected to the master data.

  4) Previous version built the report by looping over
       `employeesalary` rows. That means an employee who has NO salary
       row at all for the selected period (or ever) simply never showed
       up in the report — you could not tell "who has been paid" from
       "who does not even have a salary record yet".

       Now the report is built by looping over `employeelst` (every
       active employee matching the org/branch/emp filters), and for
       each employee we look up their salary row(s) for the selected
       year/month:
         - If salary row(s) exist  -> one report row per salary row,
           same numbers as before (gross/bonus/deduction/net/due).
         - If NO salary row exists -> one report row is still emitted
           for that employee, with all salary money-columns = 0 and
           due_salary = employee.basic_salary (i.e. "this employee's
           full basic salary for the period is outstanding because
           nothing has been recorded/paid at all").

       A new `status` field is attached to every row:
         - "not_given"  -> employee has no matching salary record
         - "due"        -> salary record exists but due_salary > 0
         - "paid"       -> salary record exists and fully paid
       This gives a clear, one-glance answer to "kader salary deoya
       ase, kader deoya hoy nai, ar koto taka dite hobe".

NOTE ON ASSUMPTIONS (please adjust to match your real field names):
  * organizationlst exposes: org_id (pk), org_name, address, phone,
    hotline, fax, email, website, org_logo.
  * branchslist exposes: branch_id (pk), branch_name, org_id (FK to org).
  * employeelst exposes: emp_id (pk), first_name, last_name, emp_code,
    org_id (FK to org), branch_id (FK to branch), basic_salary.
  * User model exposes either `is_super` or Django's built-in
    `is_superuser`, and an org FK named `org_id`. If your field names
    differ, only get_user_org_id() / is_super_user() need editing.
  * "Due salary" (when a salary row exists) = the shortfall between the
    employee's master basic_salary (employeelst) and how much of the
    BASIC was actually paid on that row (employeesalary.basic_amount /
    the "Paid Basic" column), i.e. max(master_basic - sal.basic_amount,
    0). Deductions (tax/PF/loan) and net_salary are intentionally
    EXCLUDED from this comparison — a deduction is not "still owed to
    the employee", so it must not inflate Due. Swap
    "--- DUE SALARY LOGIC ---" if your business rule is different.
  * "Due salary" (when NO salary row exists at all for the period) =
    employee.basic_salary. Change this if your business rule for an
    entirely-unrecorded period is different.
  * "Loan outstanding" = total LOAN_DISBURSEMENT minus total
    (LOAN_REPAYMENT + SALARY_DEDUCTION) for that employee overall (a
    running balance, not limited to the selected month).
  * "Payment mode" = employeesalary.payment_mode (PaymentMethod choices
    on the model), shown via get_payment_mode_display(). It reflects
    HOW that specific transaction/installment was paid; it is not a
    per-employee attribute, so rows with no transaction show blank, and
    a Month Total made of mixed-mode installments shows 'Multiple'.
"""

from collections import defaultdict
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render

from hrm.models import employeesalary, employeelst, MONTH_CHOICES, PaymentMethod
from loan_management.models import LoanTransaction, LoanType
from organizations.models import organizationlst, branchslist


def is_super_user(user):
    return bool(getattr(user, 'is_super', False)) or bool(getattr(user, 'is_superuser', False))


def get_user_org_id(user):
    """Return the pk of the logged-in user's own organization, however it's stored."""
    for attr in ('org_id_id', 'org_id', 'organization_id', 'org'):
        val = getattr(user, attr, None)
        if val is not None:
            return getattr(val, 'pk', val)
    return None


def get_org_info(org_id, organizations_qs):
    """Header dict for the report, mirrors /get_user_org_informations/."""
    org_obj = organizations_qs.filter(org_id=org_id).first() if org_id else organizations_qs.first()
    if org_obj is None:
        return {'org_name': '', 'address': '', 'phone': '', 'hotline': '',
                'fax': '', 'email': '', 'website': '', 'org_logo': ''}
    return {
        'org_name': getattr(org_obj, 'org_name', ''),
        'address': getattr(org_obj, 'address', ''),
        'phone': getattr(org_obj, 'phone', ''),
        'hotline': getattr(org_obj, 'hotline', ''),
        'fax': getattr(org_obj, 'fax', ''),
        'email': getattr(org_obj, 'email', ''),
        'website': getattr(org_obj, 'website', ''),
        'org_logo': getattr(org_obj, 'org_logo', ''),
    }


def _emp_display(emp):
    name = f"{emp.first_name or ''} {emp.last_name or ''}".strip() or "-"
    if getattr(emp, 'emp_code', ''):
        name = f"{name} ({emp.emp_code})"
    return name


@login_required
def salary_loan_report_view(request):
    is_super = is_super_user(request.user)
    user_org_id = get_user_org_id(request.user)

    org_id = request.GET.get('org_id') or ''
    branch_id = request.GET.get('branch_id') or ''
    emp_id = request.GET.get('emp_id') or ''
    salary_year = request.GET.get('salary_year') or ''
    salary_month = request.GET.get('salary_month') or ''

    # ---- Organization visibility rule ----
    if is_super:
        organizations = organizationlst.objects.all().order_by('org_name')
    else:
        organizations = (
            organizationlst.objects.filter(org_id=user_org_id).order_by('org_name')
            if user_org_id else organizationlst.objects.none()
        )
        if not org_id:
            org_id = str(user_org_id) if user_org_id else ''

    # ---- Cascading: Branch scoped to Organization ----
    branches = branchslist.objects.all().order_by('branch_name')
    if org_id:
        branches = branches.filter(org_id=org_id)

    # ---- Cascading: Employee scoped to Branch (only meaningful once a branch is picked) ----
    employees_dd = employeelst.objects.filter(is_active=True).order_by('first_name', 'last_name')
    if org_id:
        employees_dd = employees_dd.filter(org_id=org_id)
    if branch_id:
        employees_dd = employees_dd.filter(branch_id=branch_id)
    else:
        # "All Branches" selected -> force "All Employees", ignore any stale emp_id.
        emp_id = ''

    # The "Report" button submits with name="report" value="1". A hidden
    # "keep_report" field (see template) re-sends "1" whenever the user
    # just changes a filter dropdown, so the report stays visible and
    # refreshes instead of disappearing.
    show_report = request.GET.get('report') == '1' or request.GET.get('keep_report') == '1'

    report_rows = []
    grand_totals = {
        'gross_salary': Decimal('0'), 'bonus': Decimal('0'), 'total_deduction': Decimal('0'),
        'net_salary': Decimal('0'), 'loan_disbursed': Decimal('0'), 'loan_repaid': Decimal('0'),
        'loan_outstanding': Decimal('0'), 'due_salary': Decimal('0'),
    }
    counts = {'paid': 0, 'due': 0, 'not_given': 0}
    org_info = get_org_info(org_id, organizationlst.objects.all())
    selected_branch_name = ''

    if show_report:
        if branch_id:
            br = branchslist.objects.filter(branch_id=branch_id).first()
            selected_branch_name = getattr(br, 'branch_name', '') if br else ''

        # ---- Base list: ALL matching employees, salary present or not ----
        employees = employeelst.objects.filter(is_active=True).select_related('org_id', 'branch_id')
        if org_id:
            employees = employees.filter(org_id=org_id)
        if branch_id:
            employees = employees.filter(branch_id=branch_id)
        if emp_id:
            employees = employees.filter(emp_id=emp_id)
        employees = employees.order_by('first_name', 'last_name')

        emp_ids_in_report = list(employees.values_list('emp_id', flat=True))

        # ---- Salary rows for those employees, filtered by year/month (NOT by existence) ----
        salaries = (
            employeesalary.objects.filter(is_active=True, emp_id_id__in=emp_ids_in_report)
        )
        if salary_year:
            salaries = salaries.filter(salary_year=salary_year)
        if salary_month:
            salaries = salaries.filter(salary_month=salary_month)
        salaries = salaries.order_by('emp_id', '-salary_year', '-salary_month')

        # Keyed by (emp_id, year, month) so we can tell EXACTLY which
        # months are missing a record for a given employee. Also kept as
        # a flat per-employee map for the fallback path used when no
        # specific Year is selected at all (see target_months below).
        salary_map_by_period = defaultdict(list)
        salary_map_by_emp = defaultdict(list)
        for sal in salaries:
            salary_map_by_period[(sal.emp_id_id, sal.salary_year, sal.salary_month)].append(sal)
            salary_map_by_emp[sal.emp_id_id].append(sal)

        # ---- Decide which months must be walked for each employee ----
        try:
            salary_year_int = int(salary_year) if salary_year else None
        except (TypeError, ValueError):
            salary_year_int = None

        if salary_month:
            try:
                target_months = [int(salary_month)]
            except (TypeError, ValueError):
                target_months = None
        elif salary_year_int:
            # Year chosen, Month = All -> must cover all 12 months so
            # months with NO record still count as fully due.
            target_months = list(range(1, 13))
        else:
            # No Year selected -> no fixed window to walk; fall back to
            # "whatever rows exist" (previous behaviour).
            target_months = None

        # ---- Loan totals per employee (unchanged logic) ----
        loan_qs = LoanTransaction.objects.filter(employee_id__in=emp_ids_in_report, is_active=True)
        disbursed_by_emp = {
            row['employee']: row['s']
            for row in loan_qs.filter(loan_type=LoanType.LOAN_DISBURSEMENT)
            .values('employee').annotate(s=Sum('amount'))
        }
        repaid_by_emp = {
            row['employee']: row['s']
            for row in loan_qs.filter(loan_type__in=[LoanType.LOAN_REPAYMENT, LoanType.SALARY_DEDUCTION])
            .values('employee').annotate(s=Sum('amount'))
        }

        def _payment_mode_display(sal):
            # payment_mode is an IntegerField(choices=PaymentMethod.choices);
            # Django auto-generates get_payment_mode_display(). Guard against
            # payment_mode being unset (None/0-falsy) on the row.
            return sal.get_payment_mode_display() if sal.payment_mode else ''

        def _build_missing_row(emp_display, year, month_name, loan_disbursed, loan_repaid, loan_outstanding):
            # No salary row exists at all for this month -> there is no
            # snapshot to use, so the employee's CURRENT basic_salary is
            # the only figure available. This is an unavoidable estimate
            # (we cannot know what basic_salary "should have been" for a
            # month nobody ever recorded a transaction for).
            due_salary = master_basic
            counts['not_given'] += 1
            row = {
                'emp_display': emp_display,
                'salary_year': year,
                'month_name': month_name,
                'basic_amount': master_basic,
                'is_estimated_basic': True,
                'paid_basic_amount': Decimal('0'),
                # Nothing was ever paid on this period, so there is no
                # payment mode to show.
                'payment_mode_display': '',
                'gross_salary': Decimal('0'),
                'bonus': Decimal('0'),
                'total_deduction': Decimal('0'),
                'net_salary': Decimal('0'),
                'loan_disbursed': loan_disbursed,
                'loan_repaid': loan_repaid,
                'loan_outstanding': loan_outstanding,
                'due_salary': due_salary,
                'status': 'not_given',
                'has_salary': False,
                'is_installment': False,
                'is_subtotal': False,
            }
            grand_totals['due_salary'] += due_salary
            return row

        def _build_period_rows(emp_display, year, month_name, month_rows,
                                loan_disbursed, loan_repaid, loan_outstanding):
            """
            Build the report row(s) for ONE employee's ONE year+month period.

            FIX: previously, when an employee had MULTIPLE employeesalary
            rows for the exact same period (e.g. salary paid in two or
            three partial installments), each row independently compared
            its own small `basic_amount` against the FULL master basic —
            so every installment showed the SAME large Due figure, and
            that same large Due got added into grand_totals once per
            installment (e.g. two 10,000 installments against a 70,000
            basic both showed "Due 60,000", making the report look like
            120,000 was owed instead of the real 50,000).

            Now: all rows for the same employee+period are grouped
            together first. Each individual row is still shown (for
            transaction-level detail/audit, including its OWN payment
            mode), but its own Due is left at 0 with status 'partial' —
            it does NOT contribute to Due in grand_totals. ONE extra
            "Month Total" row is appended after them, with the
            installments' Paid Basic (and Gross/Bonus/Deduction/Net)
            summed together, and Due computed ONCE from that combined
            total. Only this total row's Due feeds into grand_totals and
            the Paid/Due/Not-Given counters. Its payment mode is shown
            only if every installment shared the same mode; otherwise
            'Multiple'.

            If there's only a single row for the period (the normal
            case), this behaves exactly like before — no extra "Month
            Total" row is added, since it would just duplicate the one
            real row.
            """
            if len(month_rows) == 1:
                sal = month_rows[0]
                is_estimated = sal.actual_basic_salary is None
                row_basic = sal.actual_basic_salary if not is_estimated else master_basic

                due_salary = row_basic - sal.basic_amount
                if due_salary < 0:
                    due_salary = Decimal('0')
                status = 'due' if due_salary > 0 else 'paid'
                counts[status] += 1

                rows = [{
                    'emp_display': emp_display,
                    'salary_year': year,
                    'month_name': month_name,
                    'basic_amount': row_basic,
                    'is_estimated_basic': is_estimated,
                    'paid_basic_amount': sal.basic_amount,
                    'payment_mode_display': _payment_mode_display(sal),
                    'gross_salary': sal.gross_salary,
                    'bonus': sal.bonus,
                    'total_deduction': sal.total_deduction,
                    'net_salary': sal.net_salary,
                    'loan_disbursed': loan_disbursed,
                    'loan_repaid': loan_repaid,
                    'loan_outstanding': loan_outstanding,
                    'due_salary': due_salary,
                    'status': status,
                    'has_salary': True,
                    'is_installment': False,
                    'is_subtotal': False,
                }]
                grand_totals['gross_salary'] += sal.gross_salary
                grand_totals['bonus'] += sal.bonus
                grand_totals['total_deduction'] += sal.total_deduction
                grand_totals['net_salary'] += sal.net_salary
                grand_totals['due_salary'] += due_salary
                return rows

            # ---- Multiple partial-payment rows for the same period ----
            ordered = sorted(month_rows, key=lambda s: s.salary_id)
            # Use the snapshot from the MOST RECENTLY created installment as
            # the authoritative basic for this period (in the rare case
            # basic_salary changed between installments, the latest one
            # reflects what was in effect when the period was last touched).
            latest_sal = ordered[-1]
            is_estimated = latest_sal.actual_basic_salary is None
            group_basic = latest_sal.actual_basic_salary if not is_estimated else master_basic

            total_paid_basic = Decimal('0')
            total_gross = Decimal('0')
            total_bonus = Decimal('0')
            total_deduction = Decimal('0')
            total_net = Decimal('0')
            # Track every distinct payment mode used across the installments
            # so the "Month Total" row can show a single value when all
            # installments used the same mode, or 'Multiple' when they
            # didn't (rather than picking one arbitrarily and silently
            # hiding that the rest differ).
            modes_seen = []

            rows = []
            for idx, sal in enumerate(ordered, start=1):
                total_paid_basic += sal.basic_amount
                total_gross += sal.gross_salary
                total_bonus += sal.bonus
                total_deduction += sal.total_deduction
                total_net += sal.net_salary

                installment_mode_display = _payment_mode_display(sal)
                if installment_mode_display and installment_mode_display not in modes_seen:
                    modes_seen.append(installment_mode_display)

                rows.append({
                    'emp_display': f"{emp_display} — installment {idx}/{len(ordered)}",
                    'salary_year': sal.salary_year,
                    'month_name': sal.month_name,
                    'basic_amount': group_basic,
                    'is_estimated_basic': is_estimated,
                    'paid_basic_amount': sal.basic_amount,
                    'payment_mode_display': installment_mode_display,
                    'gross_salary': sal.gross_salary,
                    'bonus': sal.bonus,
                    'total_deduction': sal.total_deduction,
                    'net_salary': sal.net_salary,
                    'loan_disbursed': loan_disbursed,
                    'loan_repaid': loan_repaid,
                    'loan_outstanding': loan_outstanding,
                    # Due is intentionally NOT shown per-installment — see
                    # the "Month Total" row below for the real combined Due.
                    'due_salary': Decimal('0'),
                    'status': 'partial',
                    'has_salary': True,
                    'is_installment': True,
                    'is_subtotal': False,
                })
                grand_totals['gross_salary'] += sal.gross_salary
                grand_totals['bonus'] += sal.bonus
                grand_totals['total_deduction'] += sal.total_deduction
                grand_totals['net_salary'] += sal.net_salary

            due_salary = group_basic - total_paid_basic
            if due_salary < 0:
                due_salary = Decimal('0')
            status = 'due' if due_salary > 0 else 'paid'
            counts[status] += 1

            if len(modes_seen) == 1:
                total_mode_display = modes_seen[0]
            elif len(modes_seen) > 1:
                total_mode_display = 'Multiple'
            else:
                total_mode_display = ''

            rows.append({
                'emp_display': f"{emp_display} — Month Total",
                'salary_year': year,
                'month_name': month_name,
                'basic_amount': group_basic,
                'is_estimated_basic': is_estimated,
                'paid_basic_amount': total_paid_basic,
                'payment_mode_display': total_mode_display,
                'gross_salary': total_gross,
                'bonus': total_bonus,
                'total_deduction': total_deduction,
                'net_salary': total_net,
                # Loan is a lifetime balance, already shown/counted on the
                # installment rows above — leave blank here to avoid
                # implying it's a per-transaction figure on this synthetic row.
                'loan_disbursed': None,
                'loan_repaid': None,
                'loan_outstanding': None,
                'due_salary': due_salary,
                'status': status,
                'has_salary': True,
                'is_installment': False,
                'is_subtotal': True,
            })
            grand_totals['due_salary'] += due_salary
            return rows

        for emp in employees:
            emp_display = _emp_display(emp)
            loan_disbursed = disbursed_by_emp.get(emp.emp_id, Decimal('0'))
            loan_repaid = repaid_by_emp.get(emp.emp_id, Decimal('0'))
            loan_outstanding = loan_disbursed - loan_repaid
            # This is the LIVE basic_salary, used only as: (a) the fallback
            # for legacy rows without a snapshot, and (b) the estimate for
            # months with no salary row at all. Rows WITH a snapshot use
            # sal.actual_basic_salary instead (see _build_period_rows).
            master_basic = emp.basic_salary or Decimal('0')

            # FIX: loan totals are a per-employee LIFETIME balance, not a
            # per-row figure. They must be added to grand_totals only ONCE
            # per employee, no matter how many report rows (months/
            # installments) that employee ends up producing below.
            loan_counted = False

            if target_months is not None:
                # ---- Explicitly walk every target month (fixes the "All
                # Months" under-counting bug) ----
                for m in target_months:
                    month_rows = salary_map_by_period.get((emp.emp_id, salary_year_int, m), [])
                    if month_rows:
                        month_name = month_rows[0].month_name
                        rows = _build_period_rows(
                            emp_display, salary_year_int, month_name, month_rows,
                            loan_disbursed, loan_repaid, loan_outstanding,
                        )
                        report_rows.extend(rows)
                    else:
                        month_name = dict(MONTH_CHOICES).get(m, '')
                        row = _build_missing_row(
                            emp_display, salary_year_int, month_name,
                            loan_disbursed, loan_repaid, loan_outstanding,
                        )
                        report_rows.append(row)
                    if not loan_counted:
                        grand_totals['loan_disbursed'] += loan_disbursed
                        grand_totals['loan_repaid'] += loan_repaid
                        grand_totals['loan_outstanding'] += loan_outstanding
                        loan_counted = True
            else:
                # ---- Fallback: no Year selected at all -> show whatever
                # periods exist for this employee, grouped the same way ----
                emp_salaries = salary_map_by_emp.get(emp.emp_id, [])
                if emp_salaries:
                    periods = sorted({(s.salary_year, s.salary_month) for s in emp_salaries},
                                      key=lambda p: (p[0] or 0, p[1] or 0), reverse=True)
                    for (y, m) in periods:
                        month_rows = salary_map_by_period.get((emp.emp_id, y, m), [])
                        month_name = month_rows[0].month_name if month_rows else ''
                        rows = _build_period_rows(
                            emp_display, y, month_name, month_rows,
                            loan_disbursed, loan_repaid, loan_outstanding,
                        )
                        report_rows.extend(rows)
                        if not loan_counted:
                            grand_totals['loan_disbursed'] += loan_disbursed
                            grand_totals['loan_repaid'] += loan_repaid
                            grand_totals['loan_outstanding'] += loan_outstanding
                            loan_counted = True
                else:
                    row = _build_missing_row(
                        emp_display, salary_year or '', '',
                        loan_disbursed, loan_repaid, loan_outstanding,
                    )
                    report_rows.append(row)
                    if not loan_counted:
                        grand_totals['loan_disbursed'] += loan_disbursed
                        grand_totals['loan_repaid'] += loan_repaid
                        grand_totals['loan_outstanding'] += loan_outstanding
                        loan_counted = True

    context = {
        'is_super': is_super,
        'organizations': organizations,
        'branches': branches,
        'employees': employees_dd,
        'years': (
            employeesalary.objects.exclude(salary_year__isnull=True)
            .values_list('salary_year', flat=True).distinct().order_by('-salary_year')
        ),
        'months': MONTH_CHOICES,
        'selected': {
            'org_id': org_id, 'branch_id': branch_id, 'emp_id': emp_id,
            'salary_year': salary_year, 'salary_month': salary_month,
        },
        'selected_branch_name': selected_branch_name,
        'org_info': org_info,
        'show_report': show_report,
        'report_rows': report_rows,
        'grand_totals': grand_totals,
        'counts': counts,
    }
    return render(request, 'hrm/report/salary_loan_report.html', context)