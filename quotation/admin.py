from django.contrib import admin

from .models import quotationDtls, quotations, quotationTerms


class quotationDtlsInline(admin.TabularInline):
    model = quotationDtls
    extra = 0
    fields = ('sl_no', 'item_name', 'item_description', 'qty', 'item_uom_id', 'sales_rate', 'item_w_dis', 'line_total')


@admin.register(quotations)
class quotationsAdmin(admin.ModelAdmin):
    list_display = ('quotation_no', 'quotation_date', 'customer_name', 'mobile_number', 'net_amount', 'status', 'is_cancel')
    list_filter = ('status', 'is_cancel', 'quotation_date')
    search_fields = ('quotation_no', 'customer_name', 'mobile_number', 'company_name')
    inlines = [quotationDtlsInline]


@admin.register(quotationTerms)
class quotationTermsAdmin(admin.ModelAdmin):
    list_display = ('title', 'org_id', 'branch_id', 'is_default', 'is_active')
    list_filter = ('is_default', 'is_active')
    search_fields = ('title',)
