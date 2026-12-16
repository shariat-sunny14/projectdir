# Item Setup > "Not Allow Chalan" flag (true hole delivery chalan e ei item ashbe na)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('item_setup', '0008_pasting_mapping_feature'),
    ]

    operations = [
        migrations.AddField(
            model_name='items',
            name='is_not_allow_chalan',
            field=models.BooleanField(default=False),
        ),
    ]
