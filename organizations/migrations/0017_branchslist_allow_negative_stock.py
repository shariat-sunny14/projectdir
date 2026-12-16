from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0016_alter_branchslist_branch_no'),
    ]

    operations = [
        migrations.AddField(
            model_name='branchslist',
            name='allow_negative_stock',
            field=models.BooleanField(default=False),
        ),
    ]
