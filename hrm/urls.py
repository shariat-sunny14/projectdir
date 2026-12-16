from django.urls import path
from . import views

app_name = 'hrm'

urlpatterns = [
    # Employee URLs
    path('employees/', views.employee_list, name='employee_list'),
    path('employees/add/', views.employee_add, name='employee_add'),
    path('employees/<int:pk>/edit/', views.employee_edit, name='employee_edit'),
    path('employees/<int:pk>/delete/', views.employee_delete, name='employee_delete'),
    path('employees/<int:pk>/', views.employee_detail, name='employee_detail'),

    # Salary URLs
    path('salary/', views.salary_list, name='salary_list'),
    path('salary/add/', views.salary_add, name='salary_add'),
    path('salary/<int:pk>/edit/', views.salary_edit, name='salary_edit'),
    path('salary/<int:pk>/delete/', views.salary_delete, name='salary_delete'),
    path('ajax_salary_check/', views.ajax_salary_check, name='ajax_salary_check'),

    # Salary Report
    path('salary/report/', views.salary_report, name='salary_report'),

    # AJAX helpers
    path('ajax/branches/', views.get_branches_by_org, name='ajax_branches'),
    path('ajax/employees/', views.get_employees_by_branch, name='ajax_employees'),
    path('ajax/employee-salary/', views.get_employee_salary_info, name='ajax_employee_salary'),
    # NEW: employee's active/outstanding loans, for the Loan Deduction picker
    path('ajax/employee-loans/', views.get_employee_active_loans, name='ajax_employee_loans'),
]