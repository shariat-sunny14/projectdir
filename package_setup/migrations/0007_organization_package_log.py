from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('organizations', '0014_organizationlst_is_manual_chalan'),
        ('package_setup', '0006_alter_package_list_package_img'),
    ]

    operations = [
        migrations.CreateModel(
            name='organization_package_log',
            fields=[
                ('log_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('action', models.CharField(choices=[('assign', 'Assign'), ('change', 'Change'), ('activate', 'Activate'), ('deactivate', 'Deactivate')], max_length=20)),
                ('note', models.CharField(blank=True, max_length=255, null=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('org', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org2package_log', to='organizations.organizationlst')),
                ('old_package', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='old_package2org_log', to='package_setup.package_list')),
                ('new_package', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='new_package2org_log', to='package_setup.package_list')),
                ('ss_creator', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2org_package_log', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ('-ss_created_on', '-log_id'),
            },
        ),
    ]
