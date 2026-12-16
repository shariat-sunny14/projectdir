from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('hrm', '0007_employeesalary_actual_basic_salary'),
    ]
    operations = [
        migrations.AddField(model_name='employeesalary', name='cash_point_ref', field=models.BigIntegerField(blank=True, db_index=True, editable=False, null=True)),
    ]
