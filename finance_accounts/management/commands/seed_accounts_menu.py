"""Add the Accounts pages to the menu tables and give users access. `migrate` already does this once (migration 0002);
use this to run it again or to give access to more users.

    python manage.py seed_accounts_menu                 # menu entries + every superuser
    python manage.py seed_accounts_menu --grant admin   # also give user 'admin' every Accounts page
    python manage.py seed_accounts_menu --grant-all     # every active user
The side menu files are rebuilt at the end, so a page refresh shows the menu.
"""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Add the Accounts pages to module_list / module_type / feature_list and give users access.'

    def add_arguments(self, parser):
        parser.add_argument('--grant', nargs='*', default=[], help='usernames to give access to all Accounts pages')
        parser.add_argument('--grant-all', action='store_true', help='give every active user access to all Accounts pages')

    def handle(self, *args, **opts):
        from django.contrib.auth import get_user_model
        from finance_accounts import menu
        log = self.stdout.write
        feats = menu.ensure_menu(log)
        menu.add_to_packages(feats, log)
        User = get_user_model()
        if opts['grant_all']:
            users = list(User.objects.filter(is_active=True))
        else:
            users = list(User.objects.filter(is_active=True, is_superuser=True))
            for uname in opts['grant']:
                u = User.objects.filter(username=uname).first()
                if u:
                    users.append(u)
                else:
                    log(self.style.WARNING('no user %s' % uname))
        menu.grant(users, feats, log)
        menu.rebuild_nav(log)
        log(self.style.SUCCESS('Accounts menu ready. Refresh the page.'))
