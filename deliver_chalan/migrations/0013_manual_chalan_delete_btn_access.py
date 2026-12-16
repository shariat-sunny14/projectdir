# Button access for Delivery Chalan List > Delivered List > manual chalan "Delete" (pura manual chalan delete):
#   "Manual Chalan Delete Btn Access"  Access  MANUALCHALANDELBTNACC
# Only users given this in User Setup > Access see the button (and only they can call the delete API).
# Only INSERTS what is missing, adds it to the packages that already carry "Manual Chalan UnApprove" access
# (else the Delivery Chalan List page) and gives it to active superusers. No chalan data is touched.

from django.db import migrations
from django.db.models import Max

FORM = ('MANUALCHALANDELBTNACC', 'Manual Chalan Delete Btn Access', 'MCDBA-01', 'MCDBTNACC', 'Access', 'MANUALCHALANUNAPPACCBTN')
REF_ALSO = '/delivery_chalan_services/'

def _add(feature_list, spec):
    link, name, no, icon, ftype, ref_link = spec
    ref = (feature_list.objects.filter(feature_page_link=ref_link).first()
           or feature_list.objects.filter(feature_page_link=REF_ALSO).first())
    f = feature_list.objects.filter(feature_page_link=link).first()
    if f:
        return f, ref
    agg = feature_list.objects.aggregate(fid=Max('feature_id'), sn=Max('serial_no'),
                                         cs=Max('ss_created_session'), ms=Max('ss_modified_session'))
    f = feature_list.objects.create(
        feature_id=(agg['fid'] or 11100000000) + 1,
        feature_no=no, feature_name=name, feature_type=ftype,
        serial_no=(agg['sn'] or 0) + 1,
        feature_code=no if ftype == 'Form' else link,
        feature_page_link=link, command_name=name, feature_icon=icon,
        module_id_id=ref.module_id_id if ref else None,
        type_id_id=ref.type_id_id if ref else None,
        is_active=True,
        ss_created_session=(agg['cs'] or 1111000000000) + 1,
        ss_modified_session=(agg['ms'] or 111200000000) + 1,
    )
    return f, ref


def forwards(apps, schema_editor):
    feature_list = apps.get_model('module_setup', 'feature_list')
    added = [_add(feature_list, FORM)]

    try:
        package_feature = apps.get_model('package_setup', 'package_feature')
    except LookupError:
        package_feature = None
    if package_feature is not None:
        for f, ref in added:
            if not ref:
                continue
            pkg_ids = set(package_feature.objects.filter(feature_id_id=ref.feature_id)
                          .exclude(package_id=None).values_list('package_id_id', flat=True))
            for pid in pkg_ids:
                if package_feature.objects.filter(package_id_id=pid, feature_id_id=f.feature_id).exists():
                    continue
                agg = package_feature.objects.aggregate(pid=Max('package_feature_id'), cs=Max('ss_created_session'),
                                                        ms=Max('ss_modified_session'))
                package_feature.objects.create(
                    package_feature_id=(agg['pid'] or 12100000000) + 1, package_id_id=pid, feature_id_id=f.feature_id,
                    is_active=True, ss_created_session=(agg['cs'] or 1210000000000) + 1,
                    ss_modified_session=(agg['ms'] or 121100000000) + 1,
                )

    # active superusers get it; then the side menu files are rebuilt (they are a cache, never fail over them)
    try:
        from django.contrib.auth import get_user_model
        from module_setup.models import feature_list as FL
        from user_setup.models import access_list
        feats = list(FL.objects.filter(feature_page_link__in=[FORM[0]]))
        for u in get_user_model().objects.filter(is_active=True, is_superuser=True):
            for f in feats:
                if not access_list.objects.filter(user_id=u, feature_id=f).exists():
                    access_list(user_id=u, feature_id=f, is_active=True).save()
        from finance_accounts import menu
        menu.rebuild_nav()
    except Exception as e:
        print('Manual Chalan Delete Btn Access not given to superusers (%s). Give it in User Setup > Access.' % e)


class Migration(migrations.Migration):

    dependencies = [
        ('deliver_chalan', '0012_due_chalan_request_btn_access'),
        ('module_setup', '0003_feature_list_command_name'),
        ('package_setup', '0008_org_package_menu'),
        ('user_setup', '0007_user_signature'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
