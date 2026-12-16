from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('select_bill_receipt', '0007_chalan_style'),
    ]

    operations = [
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='layout',
            field=models.CharField(blank=True, max_length=60, null=True),
        ),
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='style',
            field=models.CharField(blank=True, max_length=10, null=True),
        ),
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='font_size',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='font_family',
            field=models.CharField(blank=True, max_length=30, null=True),
        ),
        migrations.AddField(
            model_name='in_receipt_print_prefs',
            name='sign_offset',
            field=models.SmallIntegerField(blank=True, null=True),
        ),
    ]
