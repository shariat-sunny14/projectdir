# Counter table for auto Batch No (stock_list/batch_no.py). Only creates one new empty table:
# no existing table, row or stock quantity is touched. Safe to run on live databases.
# If the table already exists, only Django's migration state is updated.

from django.db import migrations, models


def create_table_if_missing(apps, schema_editor):
    model = apps.get_model('stock_list', 'batch_no_sequence')
    tables = schema_editor.connection.introspection.table_names()
    if model._meta.db_table not in tables:
        schema_editor.create_model(model)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('stock_list', '0009_form_submit_guard'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='batch_no_sequence',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('key', models.CharField(max_length=50, unique=True)),
                        ('last_no', models.BigIntegerField(default=0)),
                        ('updated_on', models.DateTimeField(blank=True, null=True)),
                    ],
                    options={'db_table': 'batch_no_sequence'},
                ),
            ],
            database_operations=[],
        ),
        migrations.RunPython(create_table_if_missing, noop),
    ]
