from django.urls import path
from . import views

app_name = 'hrm_report'

urlpatterns = [
    path('reports/salary-loan/', views.salary_loan_report_view, name='salary_loan_report'),
]