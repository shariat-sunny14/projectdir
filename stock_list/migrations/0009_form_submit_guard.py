# Double-submit guard table (stock_list/submit_guard.py). Touches no stock data.
# Safe to run on any database: if the table already exists (an earlier copy of 0008 created it),
# only Django's migration state is updated and the table is left as it is.

from django.db import migrations, models


def create_table_if_missing(apps, schema_editor):
    model = apps.get_model('stock_list', 'form_submit_guard')
    tables = schema_editor.connection.introspection.table_names()
    if model._meta.db_table not in tables:
        schema_editor.create_model(model)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('stock_list', '0008_stock_movement_in_stock_org_backfill'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='form_submit_guard',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('key', models.CharField(max_length=64, unique=True)),
                        ('created_on', models.DateTimeField(db_index=True)),
                    ],
                    options={'db_table': 'form_submit_guard'},
                ),
            ],
            database_operations=[],
        ),
        migrations.RunPython(create_table_if_missing, noop),
    ]
