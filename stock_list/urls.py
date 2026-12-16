from django.urls import path
from . import views
from . import item_stock_ledger
from . import batch_no

urlpatterns = [
    path('stock_list_service/', views.stockListManagerAPI, name='stock_list_service'),
    path('get_item_wise_stock/', views.getItemWiseStockAPI, name='get_item_wise_stock'),
    path('item_wise_stock_report/<int:store_id>/', views.stockReportManagerAPI, name='item_wise_stock_report'),
    path('item_wise_stock_report_view/', views.itemWiseStockReportView, name='item_wise_stock_report_view'),
    # Item Wise Stock Details: every movement with ref no / party / store + a View of the whole document
    path('get_item_wise_opening_stock_data/', item_stock_ledger.getItemWiseStockLedgerAPI, name='get_item_wise_opening_stock_data'),
    path('get_item_stock_doc_view/', item_stock_ledger.getItemStockDocViewAPI, name='get_item_stock_doc_view'),
    # Auto Batch No preview (TBB-DD-MM-YYYY-000001) for Opening Stock / Without GRN forms
    path('get_next_batch_no/', batch_no.getNextBatchNoAPI, name='get_next_batch_no'),
]
