from django.urls import path
from . import views

urlpatterns = [
    path('organizations_list/', views.organizationSetupAPI, name='organizations_list'),
    path('get_list_of_organization/', views.get_organization_dataAPI, name='get_list_of_organization'),
    path('get_organization_lists/<int:org_id>/', views.getOrganizationListAPI, name='get_organization_lists'),
    path('org_add_update/', views.organization_addupdateAPI, name='org_add_update'),
    # 
    path('get_list_of_branchs/', views.getBranchsDataAPI, name='get_list_of_branchs'),
    path('select_branch_lists/<int:branch_id>/', views.selectBranchListAPI, name='select_branch_lists'),
    path('branch_add_update/', views.branchAddUpdateAPI, name='branch_add_update'),
    # 
    path('due_coll_allow_dis_policy/', views.dueCollAllowDisPolicyManagerAPI, name='due_coll_allow_dis_policy'),
    path('get_org_due_payable/', views.get_org_due_payableAPI, name='get_org_due_payable'),
    path('get_branch_gross_discount/', views.get_branch_gross_discountAPI, name='get_branch_gross_discount'),
    path('due_bill_allow_submission/', views.dueBillAllowSubmissionAPI, name='due_bill_allow_submission'),
    path('branch_gross_discount_submission/', views.branchWiseGrossDiscountSubmissionAPI, name='branch_gross_discount_submission'),
    path('branch_wise_vat_tax_submission/', views.branchWiseVatTaxSubmissionAPI, name='branch_wise_vat_tax_submission'),
    path('get_branch_vat_tax/', views.get_branch_vat_taxAPI, name='get_branch_vat_tax'),
]