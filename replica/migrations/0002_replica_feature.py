"""
Replica flag ke main feature_list table theke replica er nijer table e shoray.

Age module_setup e "is_replica" column add kora hoyechilo (0004 migration).
Ei migration:
  1. replica_feature table banay
  2. is_replica column thakle, tick deya feature gulo notun table e copy kore
  3. main table theke is_replica column muche dey, ar module_setup 0004 er record muche dey
Fresh install e (column na thakle) config.INITIAL_REPLICA_LINKS theke tick bosay.

module_setup er purono 0004/0005 migration file ar purono replica template ei migration nije delete kore.
"""
import os

from django.db import migrations, models
import django.db.models.deletion
from django.db.migrations.recorder import MigrationRecorder

# age module_setup e banano migration (ekhon delete korte hobe)
OLD_MIGRATIONS = ['0004_feature_list_is_replica', '0005_remove_feature_list_is_replica']


def move_flags(apps, schema_editor):
    # amar age banano/ makemigrations er toiri file gulo muche fela (main app jemon chilo temon)
    import module_setup.migrations as ms_migrations
    from django.conf import settings
    ms_dir = os.path.dirname(ms_migrations.__file__)
    leftovers = [os.path.join(ms_dir, n + '.py') for n in OLD_MIGRATIONS] + [
        os.path.join(str(settings.BASE_DIR), 'templates', 'logger', 'replica_login.html'),
        os.path.join(str(settings.BASE_DIR), 'templates', 'user_list', 'replica_access_list.html'),
    ]
    for path in leftovers:
        if os.path.exists(path):
            os.remove(path)
            print('\n  removed: ' + path)

    conn = schema_editor.connection
    FeatureList = apps.get_model('module_setup', 'feature_list')
    ReplicaFeature = apps.get_model('replica', 'replica_feature')
    ReplicaAccess = apps.get_model('replica', 'replica_access')
    table = FeatureList._meta.db_table

    with conn.cursor() as cursor:
        columns = [c.name for c in conn.introspection.get_table_description(cursor, table)]

    ids = set()
    if 'is_replica' in columns:
        qn = schema_editor.quote_name
        with conn.cursor() as cursor:
            cursor.execute('SELECT feature_id FROM %s WHERE %s = %%s' % (qn(table), qn('is_replica')), [True])
            ids.update(row[0] for row in cursor.fetchall())

        # main table theke column muche fela (main model e ar ei column nai)
        field = models.BooleanField(default=False)
        field.contribute_to_class(FeatureList, 'is_replica')
        schema_editor.remove_field(FeatureList, FeatureList._meta.get_field('is_replica'))
    else:
        # column age-i muche geche: shuru r list + je feature e already replica access deya ache
        from replica.config import INITIAL_REPLICA_LINKS
        ids.update(FeatureList.objects.filter(feature_page_link__in=INITIAL_REPLICA_LINKS)
                   .values_list('feature_id', flat=True))
        ids.update(ReplicaAccess.objects.values_list('feature_id_id', flat=True))

    # module_setup er purono migration record muche fela (main app jemon chilo temon)
    MigrationRecorder(conn).migration_qs.filter(app='module_setup', name__in=OLD_MIGRATIONS).delete()

    ReplicaFeature.objects.bulk_create([ReplicaFeature(feature_id_id=i) for i in sorted(ids)], ignore_conflicts=True)


class Migration(migrations.Migration):

    dependencies = [
        ('module_setup', '0003_feature_list_command_name'),
        ('replica', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='replica_feature',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('feature_id', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='feature_id2replica_flag', to='module_setup.feature_list')),
            ],
        ),
        migrations.RunPython(move_flags, migrations.RunPython.noop),
    ]
