from django.db import migrations
from django.utils.text import slugify


def backfill_slugs(apps, schema_editor):
    Business = apps.get_model("businesses", "Business")
    used = set()
    # Oldest first, so the oldest business keeps the plain slug.
    for business in Business.objects.order_by("created_at", "id"):
        base = slugify(business.name)[:140].strip("-") or "business"
        slug, number = base, 1
        while slug in used:
            number += 1
            slug = f"{base}-{number}"
        used.add(slug)
        Business.objects.filter(pk=business.pk).update(slug=slug)


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0010_business_slug"),
    ]

    operations = [
        migrations.RunPython(backfill_slugs, migrations.RunPython.noop),
    ]
