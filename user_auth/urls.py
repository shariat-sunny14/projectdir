from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # path('accounts/login/', auth_views.LoginView.as_view(template_name='logger/singin_form.html', redirect_authenticated_user=True), name="login"),
    path('accounts/login/', views.user_loginManagerAPI, name='login'),
    path('user_wise_login/', views.user_loginAPI, name='user_wise_login'),
    path('', views.main_dashboard, name='main_dashboard'),
    path('accounts/profile/', views.main_dashboard, name='main_dashboard'),
    path('user/logout/', views.logoutuser, name='logout'),
    path('web/sites/', views.websitesManagerAPI, name='websites'),
    # 
    path('web/login/', views.websitesLoginAPI, name='websiteslogin'),
    # 
    path('fetch_organizations_list/', views.fetch_organizations, name='fetch_organizations_list'),
    path('statistics_dashboard/', views.statisticsManagerAPI, name='statistics_dashboard'),
    path('get_store_wise_stock_qty/', views.storeWiseStockQtyManagerAPI, name='get_store_wise_stock_qty'),
    path('get_total_items_values/', views.get_total_itemsManagerAPI, name='get_total_items_values'),
    path('get_total_consumption_datewise/', views.getConsumptionManagerAPI, name='get_total_consumption_datewise'),
    path('get_details_sales_invoicewise/', views.getDetailsSalesManagerAPI, name='get_details_sales_invoicewise'),
    path('get_item_wise_sales_amt/', views.getItemWiseSalesManagerAPI, name='get_item_wise_sales_amt'),
    path('get_user_org_informations/', views.getUserInfoAPI, name='get_user_org_informations'),
    path('logout-all/', views.logout_all_users, name='logout_all_users'),
    path('sys-shutdown/status/', views.sys_shutdown_status, name='sys_shutdown_status'),
    path('check-session/', views.check_session_status, name='check_session'),
    path('get_blocked_without_service_charge_payment/', views.getBlockedWithoutServiceChargePayment, name='get_blocked_without_service_charge_payment'),
    path('get_blocked_service_data_public/', views.get_blocked_service_data_public, name='get_blocked_service_data_public'),
    # password verification and reset
    path('send-reset-otp/', views.send_reset_otp, name='send_reset_otp'),
    path('verify-reset-otp/', views.verify_reset_otp, name='verify_reset_otp'),
    path('change-password/', views.change_password, name='change_password'),
    # registration
    path('register_user/', views.register_user_managerAPI, name='register_user'),
    path('get-reg-organizations/', views.getRegOrganizations, name='get_reg_organizations'),
    path('get-reg-branches/', views.getRegBranches, name='get_reg_branches'),
    path('check-signup-availability/', views.check_signup_availability, name='check_signup_availability'),
    # 
    path('send-signup-otp/', views.send_signup_otp, name='send_signup_otp'),
    path('verify-signup-otp/', views.verify_signup_otp, name='verify_signup_otp'),
]
