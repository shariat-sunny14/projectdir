"""Splits the Accounts menu into two groups (Cash Counter, Accounts), points Account Reports to the new report hub
and hides the old overview page. Then rebuilds every user's side menu."""
from django.db import migrations


def forwards(apps, schema_editor):
    from finance_accounts import menu
    from django.contrib.auth import get_user_model
    feats = menu.ensure_menu()
    menu.add_to_packages(feats)
    menu.grant(get_user_model().objects.filter(is_active=True, is_superuser=True), feats)
    try:
        menu.rebuild_nav()
    except Exception as e:  # menu files are a cache; never fail the migration over them
        print('side menu not rebuilt (%s). Save anything in User Setup > Access to rebuild it.' % e)


class Migration(migrations.Migration):

    dependencies = [
        ('finance_accounts', '0004_merge_0002_accounts_menu_0003_branch_lock'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
