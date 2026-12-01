import uuid

from django.utils.text import slugify

MAX_BASE_LENGTH = 140


def unique_business_slug(name):
    """A URL-friendly slug for a business name that no other business uses."""
    from .models import Business

    base = slugify(name)[:MAX_BASE_LENGTH].strip("-") or "business"
    try:
        uuid.UUID(base)
        base = f"{base}-shop"  # never look like a business id
    except ValueError:
        pass

    slug, number = base, 1
    while Business.objects.filter(slug=slug).exists():
        number += 1
        slug = f"{base}-{number}"
    return slug
