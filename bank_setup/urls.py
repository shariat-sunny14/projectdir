from django.urls import path
from . import views

urlpatterns = [
    path('banks_setup_manager/', views.bankSetupManagerAPI, name='banks_setup_manager'),
    path('add_banks_setup_modal/', views.addBankSetupManageAPI, name='add_banks_setup_modal'),
    path('add_update_banks/', views.addUpdateBankSetupAPI, name='add_update_banks'),
    path('get_banks_options/', views.getBankSetupOptionsAPI, name='get_banks_options'),
    path('get_banks_list/', views.getBankSetupListsAPI, name='get_banks_list'),
    path('edit_banks_setup/', views.editBankSetupManageAPI, name='edit_banks_setup'),
    # mobile banking (bKash / Nagad / Upay / uCash) accounts
    path('mobile_bank_modal/', views.mobileBankModalAPI, name='mobile_bank_modal'),
    path('add_update_mobile_bank/', views.addUpdateMobileBankAPI, name='add_update_mobile_bank'),
    path('get_mobile_banks_list/', views.getMobileBankListsAPI, name='get_mobile_banks_list'),
    # billing: Bank Name dropdown by Pay Mode
    path('get_pay_accounts/', views.getPayAccountsAPI, name='get_pay_accounts'),
]
