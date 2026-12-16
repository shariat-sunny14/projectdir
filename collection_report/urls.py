from django.urls import path
from . import views
from finance_accounts.acreport import split_report, last_8_days   # After Day Close section (finance_accounts/acreport.py)

urlpatterns = [
    path('collections_reports/', views.collectionsReportManagerAPI, name='collections_reports'),
    path('collections_details_reports/', views.collectionsDetailsReportManagerAPI, name='collections_details_reports'),
    path('get_collections_report_values/', split_report(views.collectionsReportAPI), name='get_collections_report_values'),
    # sales due collection
    path('sales_due_collection_report/', views.salesDueCollectionReportAPI, name='sales_due_collection_report'),
    path('get_sales_due_collection_report/', split_report(views.getsalesDueCollectionReportManagerAPI), name='get_sales_due_collection_report'),
    path('sales_due_coll_details_report/', views.salesDueCollDetailsReportManagerAPI, name='sales_due_coll_details_report'),
    # Billing Report Dashboard Manager
    path('billing_report_dashboard_manager/', views.billingReportDashboardManagerAPI, name='billing_report_dashboard_manager'),
    path('seven_days_billing_status_view/', views.sevenDaysBillingStatusViewManagerAPI, name='seven_days_billing_status_view'),
    path('report_seven_days_billing_status/', views.reportSevenDaysBillingManagerAPI, name='report_seven_days_billing_status'),
    path('billing_details_report/', views.billingDetailsReportManagerAPI, name='billing_details_report'),
    # Billing Report Dashboard Details View
    path('billing_report_group_details/', views.collectionReportGroupDetailsViewManagerAPI, name='billing_report_group_details'),
    path('get_group_coll_supplier_data/', split_report(views.getGroupCollSupplierDataManagerAPI), name='get_group_coll_supplier_data'),
    path('get_supplier_payments_data/', split_report(views.getSupplierPaymentsDataManagerAPI), name='get_supplier_payments_data'),
    path('get_other_expence_data/', split_report(views.getOtherExpenceDataManagerAPI), name='get_other_expence_data'),
    path('get_carring_cost_data/', split_report(views.getCarringCostDataManagerAPI), name='get_carring_cost_data'),
    path('get_reg_client_payments_data/', split_report(views.getRegClientPaymentsDataManagerAPI), name='get_reg_client_payments_data'),
    path('get_without_invoice_coll_data/', split_report(views.getWithoutInvoiceCollectionDataAPI), name='get_without_invoice_coll_data'),
    path('get_salary_and_loan_data/', split_report(views.getSalaryAndLoanDataManagerAPI), name='get_salary_and_loan_data'),
    path('get_coll_invoice_details/', views.getCollInvoiceDetailsAPI, name='get_coll_invoice_details'),
]
