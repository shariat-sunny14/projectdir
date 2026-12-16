from django.urls import path
from . import views
from . import pdf

urlpatterns = [
    path('select_bill_receipt_manager/', views.selectBillReceiptManagerAPI, name='select_bill_receipt_manager'),
    path('save_bill_receipt/', views.saveSelectBillReceiptAPI, name='save_bill_receipt'),
    path('get_bill_receipt_options/', views.getReceiptOptionManagerAPI, name='get_bill_receipt_options'),
    # print templates
    path('get_receipt_layouts/', views.getReceiptLayoutsAPI, name='get_receipt_layouts'),
    path('select_receipt_layout/', views.selectReceiptLayoutAPI, name='select_receipt_layout'),
    path('save_receipt_layout/', views.saveReceiptLayoutAPI, name='save_receipt_layout'),
    path('delete_receipt_layout/', views.deleteReceiptLayoutAPI, name='delete_receipt_layout'),
    path('select_receipt_style/', views.selectReceiptStyleAPI, name='select_receipt_style'),
    path('select_header_design/', views.selectHeaderDesignAPI, name='select_header_design'),
    # print window: the user's own Footer on / off
    path('receipt_print_pref/', views.receiptPrintPrefAPI, name='receipt_print_pref'),
    # Save PDF (server side, same document as Print)
    path('receipt_pdf/', pdf.receiptPdfAPI, name='receipt_pdf'),
    path('receipt_pdf/doc/<str:token>/', pdf.receiptPdfDocAPI, name='receipt_pdf_doc'),
]
