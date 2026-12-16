from django.urls import path
from . import views

urlpatterns = [
    path('apps_templates_manager/', views.billTemplateManagerAPI, name='apps_templates_manager'),
    path('save_apps_templates/', views.saveAppsTemplateManagerAPI, name='save_apps_templates'),
    path('get_apps_temp_options/', views.getBillTempOptionManagerAPI, name='get_apps_temp_options'),
    # card picker: use a template at once, your own template sets
    path('get_apps_temp_state/', views.getAppsTempStateAPI, name='get_apps_temp_state'),
    path('select_apps_template/', views.selectAppsTemplateAPI, name='select_apps_template'),
    path('save_apps_temp_set/', views.saveAppsTempSetAPI, name='save_apps_temp_set'),
    path('delete_apps_temp_set/', views.deleteAppsTempSetAPI, name='delete_apps_temp_set'),
]
