"""Adds the Accounts pages to module_list / module_type / feature_list, adds them to the packages in use,
gives them to superusers and rebuilds the side menus. Other users: User Setup > Access, as for any page."""
from django.db import migrations


def forwards(apps, schema_editor):
    # the real models are used on purpose: their save() hands out the next id (module_id, feature_id ...)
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
        ('finance_accounts', '0001_initial'),
        ('module_setup', '0003_feature_list_command_name'),
        ('user_setup', '0005_rename_transaction_details_servicechargepayment_payment_trans_id'),
        ('package_setup', '0006_alter_package_list_package_img'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
