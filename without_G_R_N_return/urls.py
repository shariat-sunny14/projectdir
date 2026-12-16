from django.urls import path
from . import views

urlpatterns = [
    path('without_grn_returned_list/', views.withoutGRNReturnedlistAPI, name='without_grn_returned_list'),
    path('get_wgrn_return_list_details/', views.getWGRNReturnListDetailsAPI, name='get_wgrn_return_list_details'),
    path('grn_return_details_api/', views.grnReturnDetailsManagerAPI, name='grn_return_details_api'),
    path('without_grn_details/', views.get_without_grn_details, name='without_grn_details'),
    path('sumbit_grn_returned_details/', views.sumbit_grn_returned_detailsAPI, name='sumbit_grn_returned_details'),
]