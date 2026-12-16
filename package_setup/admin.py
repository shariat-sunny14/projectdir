from django.contrib import admin
from .models import package_list, package_feature, organization_package, organization_package_log


class PackageFeatureInline(admin.TabularInline):
    model = package_feature
    extra = 1


@admin.register(package_list)
class PackageListAdmin(admin.ModelAdmin):
    list_display = ('package_id', 'package_name', 'package_code', 'is_active', 'ss_created_on')
    search_fields = ('package_name', 'package_code')
    list_filter = ('is_active',)
    inlines = [PackageFeatureInline]


@admin.register(package_feature)
class PackageFeatureAdmin(admin.ModelAdmin):
    list_display = ('package_feature_id', 'package_id', 'feature_id', 'is_active')
    list_filter = ('is_active',)
    

@admin.register(organization_package)
class OrganizationPackageAdmin(admin.ModelAdmin):
    list_display = ('org_package_id', 'org', 'package', 'is_active', 'ss_created_on')
    search_fields = ('org__org_name', 'package__package_name')
    list_filter = ('is_active', 'package')


@admin.register(organization_package_log)
class OrganizationPackageLogAdmin(admin.ModelAdmin):
    list_display = ('log_id', 'org', 'action', 'old_package', 'new_package', 'ss_creator', 'ss_created_on')
    search_fields = ('org__org_name', 'note')
    list_filter = ('action',)
    readonly_fields = [f.name for f in organization_package_log._meta.fields]
