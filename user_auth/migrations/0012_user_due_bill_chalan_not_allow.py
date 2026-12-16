# User Setup: "Due Bill Chalan Not Allow" (user wise). Default False, so no existing user changes.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('user_auth', '0011_user_is_admin'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='due_bill_chalan_not_allow',
            field=models.BooleanField(default=False),
        ),
    ]
