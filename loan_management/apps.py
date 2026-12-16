from django.apps import AppConfig


class LoanManagementConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'loan_management'


    def ready(self):
        # Registers the cash-on-hand signal handlers (pre_save/post_save/
        # post_delete on LoanTransaction) defined in signals.py. Without
        # this import the receivers are never connected.
        from . import signals  # noqa: F401