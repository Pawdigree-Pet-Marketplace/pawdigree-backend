from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0009_alter_businessdecision_action"),
    ]

    operations = [
        migrations.AddField(
            model_name="business",
            name="slug",
            field=models.SlugField(
                max_length=160, null=True, blank=True, editable=False
            ),
        ),
    ]
