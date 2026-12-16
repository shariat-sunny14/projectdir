from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('organizations', '0001_initial'),
        ('select_bill_receipt', '0003_alter_in_bill_receipts_chalan_name_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='in_bill_receipts',
            name='receipt_layout',
            field=models.CharField(blank=True, max_length=60, null=True),
        ),
        migrations.AddField(
            model_name='in_bill_receipts',
            name='chalan_layout',
            field=models.CharField(blank=True, max_length=60, null=True),
        ),
        migrations.CreateModel(
            name='in_receipt_layouts',
            fields=[
                ('layout_id', models.BigAutoField(primary_key=True, serialize=False)),
                ('layout_name', models.CharField(max_length=100)),
                ('base_preset', models.CharField(blank=True, max_length=60, null=True)),
                ('config', models.TextField(default='{}')),
                ('is_active', models.BooleanField(default=True)),
                ('ss_created_on', models.DateTimeField(auto_now_add=True)),
                ('ss_modified_on', models.DateTimeField(auto_now=True)),
                ('org_id', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='org_id2receipt_layouts', to='organizations.organizationlst')),
                ('ss_creator', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_creator2receipt_layouts', to=settings.AUTH_USER_MODEL)),
                ('ss_modifier', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='ss_modifier2receipt_layouts', to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
