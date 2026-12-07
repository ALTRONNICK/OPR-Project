from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('optimizer', '0001_initial')]
    operations = [
        migrations.AddField(
            model_name='calculation',
            name='autosave_revision',
            field=models.BigIntegerField(default=0),
        ),
    ]
