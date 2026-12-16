# Adds 2 access features (like GRN): "Opening Stock Delete Button Access" and
# "Opening Stock Unapproved Button Access". Only INSERTS 2 rows into feature list if they are
# not there yet. No stock / opening stock data is touched. Safe for live databases.
# After migrate: User Access page e user ke ei 2 ta access dile Delete / UnApp. button dekhabe.

from django.db import migrations
from django.db.models import Max

FEATURES = [
    # page_link (code used in views), name, feature_no, icon
    ('OPSDELBTNACCESS', 'Opening Stock Delete Button Access', 'OPSDB-01', 'OPSDBTNA'),
    ('OPSUNAPPRVDBTNACCESS', 'Opening Stock Unapproved Button Access', 'OPSUNAPB-01', 'OPSUNAPPROVBA'),
]


def add_features(apps, schema_editor):
    feature_list = apps.get_model('module_setup', 'feature_list')
    # same module / type as the GRN access buttons (Inventory); fallback: Opening Stock List feature
    ref = (feature_list.objects.filter(feature_page_link='GRNDELBTNACCESS').first()
           or feature_list.objects.filter(feature_page_link='/opening_stock/').first())
    for link, name, no, icon in FEATURES:
        if feature_list.objects.filter(feature_page_link=link).exists():
            continue
        agg = feature_list.objects.aggregate(
            fid=Max('feature_id'), sn=Max('serial_no'),
            cs=Max('ss_created_session'), ms=Max('ss_modified_session'))
        feature_list.objects.create(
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


def remove_features(apps, schema_editor):
    pass  # keep the rows (users may already have the access)


class Migration(migrations.Migration):

    dependencies = [
        ('opening_stock', '0002_initial'),
        ('module_setup', '0003_feature_list_command_name'),
    ]

    operations = [
        migrations.RunPython(add_features, remove_features),
    ]
