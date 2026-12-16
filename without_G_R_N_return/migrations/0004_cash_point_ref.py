from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('without_G_R_N_return', '0003_grn_return_details_dis_percentage_and_more'),
    ]
    operations = [
        migrations.AddField(model_name='grn_return_details', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
