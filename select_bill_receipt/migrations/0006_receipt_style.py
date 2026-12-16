from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('select_bill_receipt', '0005_receipt_print_prefs'),
    ]

    operations = [
        migrations.AddField(
            model_name='in_bill_receipts',
            name='receipt_style',
            field=models.CharField(blank=True, default='old', max_length=10),
        ),
    ]
