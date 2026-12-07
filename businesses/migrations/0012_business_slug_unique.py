from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0011_backfill_business_slugs"),
    ]

    operations = [
        migrations.AlterField(
            model_name="business",
            name="slug",
            field=models.SlugField(
                max_length=160, unique=True, blank=True, editable=False
            ),
        ),
    ]
