# -*- coding: utf-8 -*-
"""Feature Doc (AI Assistance) seed data: kon module kivabe kaj kore.

ALL_DOCS = sob module er doc ek list e. Notun doc jog korte hole je file e module ta ache
sekhane ekta dict jog korun, tarpor `python manage.py seed_feature_docs` abar chalan
(ager gulo duplicate hobe na).
"""
from .docs_billing import DOCS as BILLING
from .docs_operation import DOCS as OPERATION
from .docs_security import DOCS as SECURITY
from .docs_reports_purchase import DOCS as REPORTS_PURCHASE
from .docs_hrm_accounts import DOCS as HRM_ACCOUNTS

ALL_DOCS = BILLING + OPERATION + SECURITY + REPORTS_PURCHASE + HRM_ACCOUNTS

# feature_documentation er text field gulo (seed dict theke ei key gulo-i neya hoy)
TEXT_FIELDS = (
    'title', 'description', 'purpose', 'who_can_use', 'navigation', 'steps', 'required_fields',
    'validation_rules', 'permissions', 'common_mistakes', 'troubleshooting', 'tips', 'faq', 'important_notes',
)
