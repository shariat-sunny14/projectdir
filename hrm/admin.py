from django.contrib import admin
from .models import employeelst, employeesalary


@admin.register(employeelst)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ['emp_id', 'emp_code', 'first_name', 'last_name', 'designation', 'department', 'phone', 'org_id', 'branch_id', 'is_active']
    search_fields = ['emp_code', 'first_name', 'last_name', 'phone', 'designation']
    list_filter = ['is_active', 'department', 'gender', 'org_id', 'branch_id']
    readonly_fields = ['emp_id', 'ss_created_on', 'ss_modified_on', 'ss_created_session', 'ss_modified_session']


@admin.register(employeesalary)
class SalaryAdmin(admin.ModelAdmin):
    list_display = ['salary_id', 'emp_id', 'salary_month', 'salary_year', 'salary_type', 'gross_salary', 'total_deduction', 'net_salary', 'payment_mode', 'payment_date']
    search_fields = ['emp_id__first_name', 'emp_id__last_name', 'emp_id__emp_code']
    list_filter = ['salary_year', 'salary_month', 'salary_type', 'payment_mode', 'org_id', 'branch_id']
    readonly_fields = ['salary_id', 'gross_salary', 'total_deduction', 'net_salary', 'ss_created_on', 'ss_modified_on']
