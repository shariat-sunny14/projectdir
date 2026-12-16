from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('select_bill_receipt', '0008_user_print_prefs'),
    ]

    operations = [
        migrations.AddField(
            model_name='in_bill_receipts',
            name='header_design',
            field=models.CharField(blank=True, default='', max_length=20),
        ),
    ]
