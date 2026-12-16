from django.contrib import admin
from .models import AccountSettings, BranchLock, GlAccount, JournalVoucher, JournalLine, DayBook, CashSession, NonCashCheck

for m in (AccountSettings, BranchLock, GlAccount, JournalVoucher, JournalLine, DayBook, CashSession, NonCashCheck):
    admin.site.register(m)
