"""
Data migration: "Security Services" menu te "Organization Package" feature
add kore, ar sob active superuser ke oi feature er access dey.
Existing kono data change/delete kore na. Abar chalale duplicate hobe na.
"""
from django.db import migrations
from django.db.models import Max

FEATURE_LINK = '/org_package_manager/'


def _next(model, field, fallback):
    val = model.objects.aggregate(m=Max(field))['m']
    return int(val) + 1 if val is not None else fallback


def add_menu(apps, schema_editor):
    feature_list = apps.get_model('module_setup', 'feature_list')
    module_type = apps.get_model('module_setup', 'module_type')
    access_list = apps.get_model('user_setup', 'access_list')
    User = apps.get_model('user_auth', 'User')

    feature = feature_list.objects.filter(feature_page_link=FEATURE_LINK).first()
    if feature is None:
        typ = module_type.objects.filter(type_name='Security Services').order_by('type_id').first()
        if typ is None:
            print("\n  [package_setup] 'Security Services' type pawa jayni - menu item add kora holo na. "
                  "Module & Feature Setup theke manually '/org_package_manager/' add korun.")
            return
        feature = feature_list.objects.create(
            feature_id=_next(feature_list, 'feature_id', 11100000001),
            feature_no='OPKG-01',
            feature_name='Organization Package',
            feature_type='Form',
            serial_no=_next(feature_list, 'serial_no', 1),
            feature_code='ORGPACKAGE',
            feature_page_link=FEATURE_LINK,
            command_name='Organization Package',
            module_id_id=typ.module_id_id,
            type_id=typ,
            feature_icon='bx bx-package',
            is_active=True,
            ss_created_session=_next(feature_list, 'ss_created_session', 1111000000000),
            ss_modified_session=_next(feature_list, 'ss_modified_session', 111200000000),
        )

    users = list(User.objects.filter(is_superuser=True, is_active=True))
    for u in users:
        if access_list.objects.filter(user_id=u, feature_id=feature).exists():
            continue
        access_list.objects.create(
            access_id=_next(access_list, 'access_id', 20000000001),
            user_id=u,
            feature_id=feature,
            is_active=True,
            ss_creator=u,
            ss_modifier=u,
            ss_created_session=_next(access_list, 'ss_created_session', 2000000000000),
            ss_modified_session=_next(access_list, 'ss_modified_session', 101110000000),
        )

    # navbar JSON abar banano, jate menu te sathe sathe dekha jay
    try:
        from django.contrib.auth import get_user_model
        from user_auth.utils.save_navbar_context import save_navbar_json_for_user
        RealUser = get_user_model()
        for u in RealUser.objects.filter(pk__in=[x.pk for x in users]):
            save_navbar_json_for_user(u)
    except Exception as exc:  # menu JSON pore login e o update hobe
        print(f"\n  [package_setup] navbar JSON refresh skip: {exc}")


class Migration(migrations.Migration):

    dependencies = [
        ('package_setup', '0007_organization_package_log'),
        ('module_setup', '0003_feature_list_command_name'),
        ('user_setup', '0001_initial'),
        ('user_auth', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(add_menu, migrations.RunPython.noop),
    ]
