from django.urls import path
from . import views

app_name = 'loan'

urlpatterns = [
    # ---- Pages ----
    path('loan_list/', views.loan_list, name='loan_list'),
    path('loan_report/', views.loan_report, name='loan_report'),

    # ---- NEW: Org / Branch cascading dropdown ----
    path('organizations/', views.organizations_list, name='organizations_list'),
    path('branches/<int:org_id>/', views.branches_by_org, name='branches_by_org'),

    # ---- AJAX: List / detail ----
    path('data/', views.loan_data_list, name='loan_data_list'),
    path('data/<int:pk>/', views.loan_detail, name='loan_detail'),
    path('employees/search/', views.employee_search, name='employee_search'),
    path('employees/<int:emp_id>/open-loans/', views.employee_open_loans, name='employee_open_loans'),

    # ---- AJAX: Create / Update / Delete ----
    path('disbursement/create/', views.loan_disbursement_create, name='loan_disbursement_create'),
    path('repayment/create/', views.loan_repayment_create, name='loan_repayment_create'),
    path('update/<int:pk>/', views.loan_update, name='loan_update'),
    path('delete/<int:pk>/', views.loan_delete, name='loan_delete'),

    # ---- Report ----
    path('report/data/', views.loan_report_data, name='loan_report_data'),
    path('report/employee/<int:emp_id>/', views.loan_employee_detail, name='loan_employee_detail'),
]