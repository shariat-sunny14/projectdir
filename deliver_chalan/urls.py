from django.urls import path
from . import views, chalan_report

urlpatterns = [
    path('delivery_chalan_services/', views.deliveryChalanManagerAPI, name='delivery_chalan_services'),
    path('manual_delivery_chalan_service/', views.manualDeliveryChalanManagerAPI, name='manual_delivery_chalan_service'),
    path('fetch_delivery_chalan_pending/', views.fetchDeliveryChalanPendingDataAPI, name='fetch_delivery_chalan_pending'),
    path('fetch_delivery_chalan_data/', views.fetchDeliveryChalanDataAPI, name='fetch_delivery_chalan_data'),
    path('update_delivery_chalan/<int:inv_id>/', views.updateDeliveryChalanAPI, name='update_delivery_chalan'),
    path('get_delivery_chalan_data/', views.getDeliveryChalanDataAPI, name='get_delivery_chalan_data'),
    path('save_update_delivery_chalan/', views.saveandUpdateDeliveryChalanAPI, name='save_update_delivery_chalan'),
    path('delivery_chalan/', views.deliveryChalan, name="chalan_modal"),
    path('pasting_delivery_chalan/', views.pastingDeliveryChalan, name='pasting_delivery_chalan'),
    path('delivery_chalan_modified_items/', views.deliveryChalanModifiedItems, name="delivery_chalan_modified_items"),
    path('manual_delivery_chalan_receipts/', views.manualDeliveryChalanReceipts, name="manual_delivery_chalan_receipts"),
    path('delete_chalan_details_items_wise/<int:invdtl_id>/', views.deleteChalanDetailsItemsWiseAPI, name='delete_chalan_details_items_wise'),
    path('delivery_chalan_history/', views.deliveryChalanHistoryAPI, name='delivery_chalan_history'),
    path('delete_delivery_chalan/<int:chalan_id>/', views.deleteDeliveryChalanAPI, name='delete_delivery_chalan'),
    # //
    path('get_all_store_for_manual_delivery_chalan/', views.getAllStoreForManualDeliveryChalanAPI, name='get_all_store_for_manual_delivery_chalan'),
    # //
    path('drafts_manual_delivery_chalan/', views.draftManualDeliveryChalanAPI, name='drafts_manual_delivery_chalan'),
    path('save_manual_delivery_chalan/', views.saveManualDeliveryChalanAPI, name='save_manual_delivery_chalan'),
    path('edit_update_manual_delivery_chalan/<int:chalan_id>/', views.editUpdateManualDeliveryChalanManagerAPI, name='edit_update_manual_delivery_chalan'),
    path('get_manual_delivery_info/', views.getManualDeliveryInfoAPI, name='get_manual_delivery_info'),
    path('delete_manual_chalan_dtls/<int:chanaldtl_id>/', views.deleteManualDeliveryChalanDtlsAPI, name='delete_manual_chalan_dtls'),
    path('delete_manual_chalan/<int:chalan_id>/', views.deleteManualChalanAPI, name='delete_manual_chalan'),
    path('update_drafts_manual_delivery_chalan/', views.updateDraftsManualDeliveryChalanAPI, name='update_drafts_manual_delivery_chalan'),
    path('update_manual_delivery_chalan/', views.updateManualDeliveryChalanAPI, name='update_manual_delivery_chalan'),
    # 
    path('unapproved_manual_delivery_chalan/', views.unApprovedManualDeliveryChalanAPI, name='unapproved_manual_delivery_chalan'),
    path('unapprove_delivery_chalan_details/', views.unApprovedManualDeliveryChalanDetailsAPI, name='unapprove_delivery_chalan_details'),
    # 
    path('pending_approval_manual_chalan/', views.pendingApprovalManualChalanAPI, name='pending_approval_manual_chalan'),
    path('get_unapprove_manual_delivery_chalan_data/', views.fetchpendingUnApproDeliveryChalanDataAPI, name='get_unapprove_manual_delivery_chalan_data'),
    # Due Bill Chalan Approval (Branch Setup > Due Bill Chalan Not Allow)
    path('due_bill_chalan_approval/', views.dueBillChalanApprovalManagerAPI, name='due_bill_chalan_approval'),
    path('due_bill_chalan_approval_list/', views.dueBillChalanApprovalListAPI, name='due_bill_chalan_approval_list'),
    path('due_bill_chalan_approve/', views.dueBillChalanApproveAPI, name='due_bill_chalan_approve'),
    path('due_bill_chalan_invoice_items/', views.dueBillChalanInvoiceItemsAPI, name='due_bill_chalan_invoice_items'),
    path('due_chalan_request/', views.dueChalanRequestAPI, name='due_chalan_request'),
    # Delivery Chalan Report (store / item / supplier / manual chalan)
    path('delivery_chalan_report/', chalan_report.deliveryChalanReportAPI, name='delivery_chalan_report'),
]
