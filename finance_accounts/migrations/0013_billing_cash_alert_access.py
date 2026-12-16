# Adds 2 Billing form button access features (like "UnApprove Chalan List Btn Access"):
#   "Cash Closing Review Btn Access"        (CASHREVIEWBTNACCSS)
#   "bKash / Card Verification Btn Access"  (NONCASHVERBTNACCSS)
# Only INSERTS rows that are not there yet (feature list + the packages that already carry the
# billing buttons). No billing / cash data is touched. Safe for live databases.
# After migrate: User Setup > Access e user ke ei access dile billing form e button, bell e list
# ar side menu te count dekhabe.

from django.db import migrations
from django.db.models import Max

FEATURES = [
    # page_link (code used in code), name, feature_no, icon
    ('CASHREVIEWBTNACCSS', 'Cash Closing Review Btn Access', 'CCRBA-01', 'CCRBTNACC'),
    ('NONCASHVERBTNACCSS', 'bKash / Card Verification Btn Access', 'NCVBA-01', 'NCVBTNACC'),
]
REF = 'UNAPPROCHALANBACC'   # same module / type as the other Billing form buttons


def add_features(apps, schema_editor):
    feature_list = apps.get_model('module_setup', 'feature_list')
    ref = (feature_list.objects.filter(feature_page_link=REF).first()
           or feature_list.objects.filter(feature_page_link='DELCHALANBTNACCSS').first())
    added = []
    for link, name, no, icon in FEATURES:
        f = feature_list.objects.filter(feature_page_link=link).first()
        if f:
            added.append(f)
            continue
        agg = feature_list.objects.aggregate(
            fid=Max('feature_id'), sn=Max('serial_no'),
            cs=Max('ss_created_session'), ms=Max('ss_modified_session'))
        f = feature_list.objects.create(
            feature_id=(agg['fid'] or 11100000000) + 1,
            feature_no=no,
            feature_name=name,
            feature_type='Access',
            serial_no=(agg['sn'] or 0) + 1,
            feature_code=link,
            feature_page_link=link,
            command_name=name,
            feature_icon=icon,
            module_id_id=ref.module_id_id if ref else None,
            type_id_id=ref.type_id_id if ref else None,
            is_active=True,
            ss_created_session=(agg['cs'] or 1111000000000) + 1,
            ss_modified_session=(agg['ms'] or 111200000000) + 1,
        )
        added.append(f)

    # non-superusers can only be given what is in their package: put the 2 accesses in every
    # package that already has the UnApprove Chalan List button access
    if not ref:
        return
    try:
        package_feature = apps.get_model('package_setup', 'package_feature')
    except LookupError:
        return
    pkg_ids = set(package_feature.objects.filter(feature_id_id=ref.feature_id)
                  .exclude(package_id=None).values_list('package_id_id', flat=True))
    for pid in pkg_ids:
        for f in added:
            if package_feature.objects.filter(package_id_id=pid, feature_id_id=f.feature_id).exists():
                continue
            agg = package_feature.objects.aggregate(
                pid=Max('package_feature_id'), cs=Max('ss_created_session'), ms=Max('ss_modified_session'))
            package_feature.objects.create(
                package_feature_id=(agg['pid'] or 12100000000) + 1,
                package_id_id=pid,
                feature_id_id=f.feature_id,
                is_active=True,
                ss_created_session=(agg['cs'] or 1210000000000) + 1,
                ss_modified_session=(agg['ms'] or 121100000000) + 1,
            )


def remove_features(apps, schema_editor):
    pass  # keep the rows (users may already have the access)


class Migration(migrations.Migration):

    dependencies = [
        ('finance_accounts', '0012_payment_correction'),
        ('module_setup', '0003_feature_list_command_name'),
        ('package_setup', '0008_org_package_menu'),
    ]

    operations = [
        migrations.RunPython(add_features, remove_features),
    ]
