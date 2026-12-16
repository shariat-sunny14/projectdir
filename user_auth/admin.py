from django.contrib import admin
from .models import User, SystemShutdown, isWebsiteActivator

# Register your models here.
admin.site.register(User)
admin.site.register(SystemShutdown)
admin.site.register(isWebsiteActivator)