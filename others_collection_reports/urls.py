from django.urls import path
from . import views
from finance_accounts.acreport import split_report, last_8_days   # After Day Close section (finance_accounts/acreport.py)

urlpatterns = [
    path('others_bank_bkash_etc_collection_summary_report/', split_report(views.othersBankBkashEtcCollectionSummaryReportAPI), name='others_bank_bkash_etc_collection_summary_report'),
    path('previous_remaining_from_total_net_collection/', split_report(views.previousRemainingFromTotalNetCollectionAPI, section=False), name='previous_remaining_from_total_net_collection'),
    path('present_to_seven_days_collection_summary_report/', split_report(views.presentToSevenDaysCollectionSummaryReportAPI, dates=last_8_days), name='present_to_seven_days_collection_summary_report'),
]