from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('select_bill_receipt', '0004_receipt_layouts'),
    ]

    operations = [
        migrations.CreateModel(
            name='in_receipt_print_prefs',
            fields=[
                ('pref_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('doc', models.CharField(max_length=10)),
                ('footer', models.BooleanField(blank=True, null=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='receipt_print_prefs', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'unique_together': {('user', 'doc')},
            },
        ),
    ]
