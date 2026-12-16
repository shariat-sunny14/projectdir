from django.contrib import admin

# Register your models here.

from .models import organizationlst, branchslist

# Register your models here.
admin.site.register(organizationlst)
admin.site.register(branchslist)