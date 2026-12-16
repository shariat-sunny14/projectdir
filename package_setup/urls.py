from django.urls import path
from . import views
from . import org_package_views

app_name = 'package_setup'

urlpatterns = [
    path('package_list/', views.package_list_view, name='package_list'),
    path('create/', views.package_create_view, name='package_create'),
    path('edit/<int:package_id>/', views.package_edit_view, name='package_edit'),
    path('detail/<int:package_id>/', views.package_detail_view, name='package_detail'),
    path('delete/<int:package_id>/', views.package_delete_view, name='package_delete'),
    path('toggle-status/<int:package_id>/', views.package_toggle_status, name='package_toggle_status'),
    # 
    path('show_package_details_modal/<int:package_id>/', views.showPackageDetailsModalManageAPI, name="show_package_details_modal"),
    path('package_confirm_view/<int:package_id>/', views.package_confirm_view, name="package_confirm_view"),
    # Organization <-> Package manager (Security Services menu)
    path('org_package_manager/', org_package_views.org_package_manager, name='org_package_manager'),
    path('org_package_assign/', org_package_views.org_package_assign, name='org_package_assign'),
    path('org_package_toggle/', org_package_views.org_package_toggle, name='org_package_toggle'),
    path('org_package_history/<int:org_id>/', org_package_views.org_package_history, name='org_package_history'),
]