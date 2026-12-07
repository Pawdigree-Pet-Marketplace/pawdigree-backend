from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0013_user_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="delivery_address",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="user",
            name="delivery_city_district",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="user",
            name="delivery_instructions",
            field=models.TextField(blank=True, default=""),
        ),
    ]
