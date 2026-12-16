# Closed day correction register: salary / loan changed after its day was closed (see closedday.py).

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('finance_accounts', '0016_after_close_entry'),
    ]

    operations = [
        migrations.CreateModel(
            name='ClosedDayCorrection',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('org_id', models.BigIntegerField(blank=True, db_index=True, null=True)),
                ('branch_id', models.BigIntegerField(blank=True, db_index=True, null=True)),
                ('date', models.DateField(db_index=True)),
                ('model_label', models.CharField(max_length=100)),
                ('object_pk', models.CharField(max_length=64)),
                ('action', models.CharField(default='update', max_length=10)),
                ('before', models.JSONField(blank=True, null=True)),
                ('after', models.JSONField(blank=True, null=True)),
                ('created_on', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('user', models.ForeignKey(null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'fa_closed_day_correction',
                'ordering': ['id'],
                'indexes': [models.Index(fields=['model_label', 'object_pk'], name='fa_cdc_model_pk')],
            },
        ),
    ]
