# After Day Close register: what an admin saved after the branch's Day Close (see afterclose.py).

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('finance_accounts', '0015_noncash_after_close'),
    ]

    operations = [
        migrations.CreateModel(
            name='AfterCloseEntry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('org_id', models.BigIntegerField(blank=True, db_index=True, null=True)),
                ('branch_id', models.BigIntegerField(db_index=True)),
                ('day_date', models.DateField(db_index=True)),
                ('model_label', models.CharField(max_length=100)),
                ('object_pk', models.CharField(max_length=64)),
                ('action', models.CharField(choices=[('create', 'Created'), ('update', 'Changed'), ('delete', 'Deleted')], default='create', max_length=10)),
                ('view', models.CharField(blank=True, default='', max_length=150)),
                ('created_on', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('user', models.ForeignKey(null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'fa_after_close_entry',
                'ordering': ['-created_on', '-id'],
                'indexes': [models.Index(fields=['model_label', 'object_pk'], name='fa_ace_model_pk'),
                            models.Index(fields=['branch_id', 'day_date'], name='fa_ace_branch_day')],
            },
        ),
    ]
