from django.contrib import admin
from .models import feature_documentation

# ---------------------------------------------------------------------------
# BUG FIX: this file used to also re-register module_list, module_type and
# feature_list. Those models already have their own ModelAdmin registered
# inside module_setup/admin.py, so registering them again here raises
#   django.contrib.admin.sites.AlreadyRegistered
# and can crash the whole admin site on startup. This app only owns
# feature_documentation, so it only registers that.
# ---------------------------------------------------------------------------


@admin.register(feature_documentation)
class FeatureDocumentationAdmin(admin.ModelAdmin):
    list_display = ('feature_doc_id', 'title', 'module_id', 'type_id', 'feature_id', 'is_active', 'ss_created_on')
    list_filter = ('module_id', 'type_id', 'is_active')
    search_fields = ('title', 'description', 'feature_id__feature_name')
