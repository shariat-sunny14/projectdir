from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('select_bill_receipt', '0009_header_design'),
    ]

    operations = [
        migrations.AddField(
            model_name='in_bill_receipts',
            name='header_color',
            field=models.CharField(blank=True, default='', max_length=7),
        ),
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='header',
            field=models.CharField(blank=True, max_length=20, null=True),
        ),
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='header_color',
            field=models.CharField(blank=True, max_length=7, null=True),
        ),
    ]
