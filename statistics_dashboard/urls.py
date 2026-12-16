from django.urls import path
from . import views
from finance_accounts.acreport import split_report, last_8_days   # After Day Close section (finance_accounts/acreport.py)

app_name = 'statistics_dashboard'

urlpatterns = [
    path('get_statistics_total_cash_coll_report/', split_report(views.statisticsTotalCashCollReportAPI), name='get_statistics_total_cash_coll_report'),
    path('get_statistics_total_sales_report/', split_report(views.statisticsTotalSalesReportAPI), name='get_statistics_total_sales_report'),
    path('get_statistics_total_dues_report/', split_report(views.statisticsTotalDuesReportAPI), name='get_statistics_total_dues_report'),
    # redesigned dashboard: all widgets from one call
    path('get_dashboard_data/', views.statisticsDashboardDataAPI, name='get_dashboard_data'),
]
