from django.urls import path
from . import views
from . import paycorrect

urlpatterns = [
    path('accounts/', views.home, name='fa_home'),
    path('accounts/day-close/', views.day_close, name='fa_day_close'),
    path('accounts/cash-session/', views.cash_session, name='fa_cash_session'),
    path('accounts/cash-review/', views.cash_review, name='fa_cash_review'),
    path('accounts/noncash-verify/', views.noncash, name='fa_noncash'),
    path('accounts/chart-of-accounts/', views.coa, name='fa_coa'),
    path('accounts/journals/', views.journals, name='fa_journals'),
    path('accounts/reports/', views.report, name='fa_reports'),
    path('accounts/reports/<slug:kind>/', views.report, name='fa_report'),
    path('accounts/cash-points/', views.cash_points, name='fa_cash_points'),
    path('accounts/settings/', views.acct_settings, name='fa_settings'),
    # Billing Service > Payment Correction (same-day pay mode / amount change, logged)
    path('payment_correction/', paycorrect.page, name='payment_correction'),
]
