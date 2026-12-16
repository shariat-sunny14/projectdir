from django.urls import path
from . import views

urlpatterns = [
    # pages
    path('quotation/', views.quotation_formAPI, name='quotation_form'),
    path('quotation_list/', views.quotation_listAPI, name='quotation_list'),
    path('quotation_print/', views.quotation_printAPI, name='quotation_print'),
    # data
    path('get_quotation_list/', views.get_quotation_listAPI, name='get_quotation_list'),
    path('save_quotation/', views.save_quotationAPI, name='save_quotation'),
    path('quotation_status/', views.quotation_statusAPI, name='quotation_status'),
    path('quotation_search_items/', views.quotation_search_itemsAPI, name='quotation_search_items'),
    path('quotation_search_clients/', views.quotation_search_clientsAPI, name='quotation_search_clients'),
    path('quotation_uom_list/', views.quotation_uom_listAPI, name='quotation_uom_list'),
    path('quotation_branch_info/', views.quotation_branch_infoAPI, name='quotation_branch_info'),
    # quotation -> billing (billing page e quotation er item/client load)
    path('quotation_to_bill/', views.quotation_to_billAPI, name='quotation_to_bill'),
    # terms & conditions setup
    path('quotation_terms_list/', views.quotation_terms_listAPI, name='quotation_terms_list'),
    path('quotation_terms_save/', views.quotation_terms_saveAPI, name='quotation_terms_save'),
    path('quotation_terms_delete/', views.quotation_terms_deleteAPI, name='quotation_terms_delete'),
]
