# Adds User.is_admin (app admin role).
# All admin-only facilities that used to check is_staff now check is_admin; is_staff keeps only the
# "All branches" access. So nobody loses anything, every user who is is_staff today also gets is_admin=True.

from django.db import migrations, models


def copy_staff_to_admin(apps, schema_editor):
    User = apps.get_model('user_auth', 'User')
    User.objects.filter(is_staff=True).update(is_admin=True)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('user_auth', '0010_signupotp'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='is_admin',
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(copy_staff_to_admin, noop),
    ]
