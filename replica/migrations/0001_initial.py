from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('module_setup', '0003_feature_list_command_name'),
    ]

    operations = [
        migrations.CreateModel(
            name='replica_access',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('is_active', models.BooleanField(default=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('feature_id', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='feature_id2replica_access', to='module_setup.feature_list')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='ss_creator2replica_access', to=settings.AUTH_USER_MODEL)),
                ('user_id', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='user_id2replica_access', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'unique_together': {('user_id', 'feature_id')},
            },
        ),
    ]
