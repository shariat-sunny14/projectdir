from django.urls import path, re_path
from . import views

urlpatterns = [
    path('accounts/rep/v2/login/', views.replica_login_page, name='replica_login'),
    path('accounts/rep/v2/login/submit/', views.replica_login_submit, name='replica_login_submit'),
    # main login er jonno replica setting (User Access tab, "Replica?" tick)
    path('rep/v2/_replica/access_tab/', views.access_tab, name='replica_access_tab'),
    path('rep/v2/_replica/save_access/', views.save_replica_access, name='save_user_replica_access'),
    path('rep/v2/_replica/feature_flag/', views.set_feature_flag, name='replica_feature_flag'),
    # replica login er shob URL: /rep/v2/<main url>
    re_path(r'^rep/v2/(?P<rest>.*)$', views.replica_router, name='replica_router'),
]
