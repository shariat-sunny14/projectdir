# Generated for pasting item mapping feature on 2026-11-28

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('others_setup', '0001_initial'),
        ('item_setup', '0006_items_is_pasting'),
    ]

    operations = [
        migrations.CreateModel(
            name='item_pasting_map',
            fields=[
                ('pasting_map_id', models.BigAutoField(default=1239010000000, editable=False, primary_key=True, serialize=False)),
                ('qty', models.DecimalField(decimal_places=4, default=0, max_digits=14)),
                ('remarks', models.CharField(blank=True, max_length=255, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('ss_created_session', models.BigIntegerField(blank=True, default=12390000000000, editable=False, null=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('ss_modified_session', models.BigIntegerField(blank=True, default=11239000000000, editable=False, null=True)),
                ('component_item_id', models.ForeignKey(on_delete=django.db.models.deletion.DO_NOTHING, related_name='component_item2pasting_map', to='item_setup.items')),
                ('item_uom_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='item_uom2pasting_map', to='others_setup.item_uom')),
                ('org_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org_id2item_pasting_map', to='organizations.organizationlst')),
                ('pasting_item_id', models.ForeignKey(on_delete=django.db.models.deletion.DO_NOTHING, related_name='pasting_item2pasting_map', to='item_setup.items')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2item_pasting_map', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2item_pasting_map', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'unique_together': {('pasting_item_id', 'component_item_id')},
            },
        ),
    ]
