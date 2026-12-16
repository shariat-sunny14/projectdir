"""
Replica login er setting. Main system er kono app er code e haat deya hoy na,
shob replica folder er bhitore.

Kon feature replica te thakbe:
  1. Module & Feature Setup e feature edit korle "Replica?" tick ache
     (replica nijer table e save hoy, main feature_list e na).
  2. User Setup > Access > "Replica Access" tab e je user ke je feature
     tick deya hobe, replica login e oi user shudhu oi gulo pabe.
"""

# Ei page gulo replica mode e shob shomoy khola thakbe (dashboard ityadi)
REPLICA_ALWAYS_ALLOWED = [
    '/',
    '/accounts/profile/',
]

# Bell notification: kon section replica te dekhabe.
# section key: (notification table er id, replica feature er page link/ code)
# User er Replica Access e oi feature thakle section dekhabe, na thakle lukabe ar count e jog hobe na.
NOTIFICATION_SECTIONS = {
    'grouped_invoice': ('delChalanTable', '/delivery_chalan_services/'),        # Delivery Chalan Info
    'grouped_manual_chalan': ('manualChalanTable', '/pending_approval_manual_chalan/'),  # Manual Delivery Chalan Pending List
    'grouped_grn': ('grnTable', 'GRNAPPROVEBTN'),                               # GRN Unapprove Info
    'grouped_lp': ('lpTable', 'LPAPPRACCSS'),                                   # LP Unapprove Info
    'grouped_mretrec': ('mretrecTable', 'MRETRECAPPROVEBTN'),                   # Manual Return Receive Approve Info
    'grouped_trans': ('storeTrnsTable', 'STORETRANSAPPBTN'),                    # Store Transfer Approve Info
    'grouped_stock_recon': ('stockRecTable', 'STOCKRECONAPPBTN'),               # Stock Reconciliation Approve Info
}

# Notun install e prothom bar ei feature gulo "Replica?" tick hoye thakbe
INITIAL_REPLICA_LINKS = [
    '/store_wise_setup_mode/',
    '/select_bill_receipt_manager/',
    '/apps_templates_manager/',
    '/login_themes_manager/',
    '/due_coll_allow_dis_policy/',
    '/package_list/',
    '/feature-doc/',
    '/item_setup/',
    '/type_uom_category/',
    '/supplier_manufacturer_setup/',
    '/store_setup/',
    '/user_setup/',
    '/module_feature_setup/',
    '/organizations_list/',
    '/departments_list/',
    '/business_to_business_percentage/',
    '/business_to_business_rate_setup/',
    '/drivers_setup_manager/',
    '/banks_setup_manager/',
    '/pasting_item_mapping/',
    '/stock_list_service/',
    '/stock_reconciliation_service/',
    '/item_wise_stock_report_view/',
    '/item_pos_billing/',
    '/invoice_list/',
    '/due_refund_cancel_services/',
    '/post_order_update_services/',
    '/quotation/',
    '/quotation_list/',
    'DELCHALANBTNACCSS',
    'GRNRBTNACCSS',
    'INVUPBTNACCSS',
    'CANDUECOLLREFBTNACCSS',
    'SALESRBTNACCSS',
    'COLLREPORTBTNACCSS',
    'DUEREPORTBTNACCSS',
    'INVLBTNACCSS',
    '/stock_receive_without_grn_list/',
    '/add_receive_stock_withoutgrn/',
    '/delivery_chalan_services/',
    'MANUALCHALANUNAPPACCBTN',
    '/pending_approval_manual_chalan/',
    'MANUALCHAAPPANDPACCB',
    'APPROPENLISTBTNACC',
    'STOCKRECONAPPBTN',
    'GRNAPPROVEBTN',
    '/sales_report_services/',
    '/collections_reports/',
    '/due_reports/',
    '/supplier_opening_balance/',
    '/supplier_client_payments_services/',
    '/suppliers_ledger_report_lists/',
]
