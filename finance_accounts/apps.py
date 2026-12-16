from django.apps import AppConfig


class FinanceAccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'finance_accounts'
    verbose_name = 'Accounts (double entry + daily cash close)'

    def ready(self):
        from . import stamp
        stamp.connect()
