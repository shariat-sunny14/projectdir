from django.urls import path
from . import views

urlpatterns = [
    path('feature-doc/', views.feature_doc_list, name='feature_doc_list'),
    path('feature-doc/add/', views.feature_doc_create, name='feature_doc_create'),
    path('feature-doc/<int:pk>/', views.feature_doc_detail, name='feature_doc_detail'),
    path('feature-doc/<int:pk>/edit/', views.feature_doc_update, name='feature_doc_update'),
    path('feature-doc/<int:pk>/delete/', views.feature_doc_delete, name='feature_doc_delete'),

    # cascading dropdown AJAX
    path('feature-doc/ajax/load-types/', views.ajax_load_types, name='ajax_load_types'),
    path('feature-doc/ajax/load-features/', views.ajax_load_features, name='ajax_load_features'),

    # AI Software Trainer integration
    path('feature-doc/ai/lookup/', views.ai_trainer_lookup, name='ai_trainer_lookup'),
    # 
    path('ajax/feature-titles/', views.feature_title_list, name='feature_title_list'),
    path('ajax/feature-detail/<int:doc_id>/', views.feature_detail, name='feature_detail'),
]
