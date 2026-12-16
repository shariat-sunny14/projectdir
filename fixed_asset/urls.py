from django.urls import path
from . import views

urlpatterns = [
    path('fixed_asset_report/', views.fixedAssetReportManagerAPI, name='fixed_asset_report'),
    path('fixed_asset_report_dtls_view/<int:store_id>/', views.fixedAssetReportDtlsViewManagerAPI, name='fixed_asset_report_dtls_view'),
    path('profit_loss_report_view/', views.profitLossReportDtlsViewManagerAPI, name='profit_loss_report_view'),
]
