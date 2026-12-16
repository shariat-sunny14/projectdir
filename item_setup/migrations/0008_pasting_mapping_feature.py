# Data migration: register "Pasting Item Mapping" in the nav menu / access control.
# - feature_list e notun feature add kore (Item Setup er same module + type e)
# - je package e Item Setup ache, sekhane ei feature o add kore
# - je user er Item Setup access ache, take ei feature er access dey
# - affected user der navbar JSON abar generate kore

from django.db import migrations

FEATURE_LINK = '/pasting_item_mapping/'
ITEM_SETUP_LINK = '/item_setup/'


def _next_ids(Model, pk_name, pk_default, cs_default, ms_default):
    """Same id logic as the model's custom save() (historical models don't run it)."""
    qs = Model.objects.all()
    if not qs.exists():
        return pk_default, cs_default, ms_default
    last_pk = getattr(qs.latest(pk_name), pk_name)
    last_cs = qs.latest('ss_created_session').ss_created_session or cs_default
    last_ms = qs.latest('ss_modified_session').ss_modified_session or ms_default
    return int(last_pk) + 1, int(last_cs) + 1, int(last_ms) + 1


def add_feature(apps, schema_editor):
    feature_list = apps.get_model('module_setup', 'feature_list')
    package_feature = apps.get_model('package_setup', 'package_feature')
    access_list = apps.get_model('user_setup', 'access_list')

    item_setup_feature = feature_list.objects.filter(feature_page_link=ITEM_SETUP_LINK).order_by('feature_id').first()

    feature = feature_list.objects.filter(feature_page_link=FEATURE_LINK).first()
    if feature is None:
        fid, cs, ms = _next_ids(feature_list, 'feature_id', 11100000001, 1111000000000, 111200000000)
        serial = None
        if item_setup_feature and item_setup_feature.serial_no is not None:
            serial = int(item_setup_feature.serial_no) + 1
        feature = feature_list.objects.create(
            feature_id=fid,
            feature_no=str(fid),
            feature_name='Pasting Item Mapping',
            feature_type=item_setup_feature.feature_type if item_setup_feature else None,
            serial_no=serial,
            feature_code='PASTING_MAP',
            feature_page_link=FEATURE_LINK,
            module_id=item_setup_feature.module_id if item_setup_feature else None,
            type_id=item_setup_feature.type_id if item_setup_feature else None,
            feature_icon='bx bx-git-merge',
            is_active=True,
            ss_created_session=cs,
            ss_modified_session=ms,
        )

    if item_setup_feature is None:
        return

    # package: Item Setup ache emon shob package e add
    pkg_ids = package_feature.objects.filter(
        feature_id=item_setup_feature, is_active=True
    ).values_list('package_id', flat=True).distinct()
    for pkg_id in pkg_ids:
        if package_feature.objects.filter(package_id_id=pkg_id, feature_id=feature).exists():
            continue
        pid, cs, ms = _next_ids(package_feature, 'package_feature_id', 12100000001, 1210000000000, 121100000000)
        package_feature.objects.create(
            package_feature_id=pid, package_id_id=pkg_id, feature_id=feature, is_active=True,
            ss_created_session=cs, ss_modified_session=ms,
        )

    # access: Item Setup access ache emon shob user ke dey
    user_ids = list(access_list.objects.filter(
        feature_id=item_setup_feature, is_active=True
    ).values_list('user_id', flat=True).distinct())
    for uid in user_ids:
        if access_list.objects.filter(user_id_id=uid, feature_id=feature).exists():
            continue
        aid, cs, ms = _next_ids(access_list, 'access_id', 20000000001, 2000000000000, 101110000000)
        access_list.objects.create(
            access_id=aid, user_id_id=uid, feature_id=feature, is_active=True,
            ss_created_session=cs, ss_modified_session=ms,
        )

    # navbar JSON refresh (fail korle shudhu Access page e Save dilei hobe)
    try:
        from django.contrib.auth import get_user_model
        from user_auth.utils.save_navbar_context import save_navbar_json_for_user
        User = get_user_model()
        for u in User.objects.filter(pk__in=[u for u in user_ids if u]):
            try:
                save_navbar_json_for_user(u)
            except Exception as e:
                print('navbar refresh failed for', u.pk, e)
    except Exception as e:
        print('navbar refresh skipped:', e)


def remove_feature(apps, schema_editor):
    feature_list = apps.get_model('module_setup', 'feature_list')
    package_feature = apps.get_model('package_setup', 'package_feature')
    access_list = apps.get_model('user_setup', 'access_list')
    for f in feature_list.objects.filter(feature_page_link=FEATURE_LINK):
        access_list.objects.filter(feature_id=f).delete()
        package_feature.objects.filter(feature_id=f).delete()
        f.delete()


class Migration(migrations.Migration):

    dependencies = [
        ('item_setup', '0007_item_pasting_map'),
        ('module_setup', '0003_feature_list_command_name'),
        ('package_setup', '0006_alter_package_list_package_img'),
        ('user_setup', '0005_rename_transaction_details_servicechargepayment_payment_trans_id'),
    ]

    operations = [
        migrations.RunPython(add_feature, remove_feature),
    ]
