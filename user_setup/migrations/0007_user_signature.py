from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('user_setup', '0006_servicechargepayment_approved_by_approved_on'),
    ]

    operations = [
        migrations.CreateModel(
            name='user_signature',
            fields=[
                ('sign_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('sign_data', models.TextField(blank=True, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2user_signature', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2user_signature', to=settings.AUTH_USER_MODEL)),
                ('user_id', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='user_id2signature', to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
