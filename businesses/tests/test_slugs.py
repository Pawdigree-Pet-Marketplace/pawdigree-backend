import importlib
import uuid

import pytest
from django.apps import apps
from django.urls import reverse
from rest_framework import status

from businesses.models import Business

pytestmark = pytest.mark.django_db


@pytest.fixture
def make_business(vendor):
    def _make(name, owner=None, **extra):
        values = {
            "vendor": owner or vendor,
            "name": name,
            "description": "A shop",
            "contact": "+256700123459",
            "email": "shop@example.com",
            "address": "Kampala Road",
            "city_district": "Kampala",
            "verification_status": Business.VerificationStatus.APPROVED,
        }
        values.update(extra)
        return Business.objects.create(**values)

    return _make


def slug_url(slug):
    return reverse("business-public-by-slug", kwargs={"slug": slug})


def test_slug_is_made_from_the_name(make_business):
    assert make_business("Bam Bam Pawws").slug == "bam-bam-pawws"


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Ari's Pet Haven", "aris-pet-haven"),
        ("  Paws & Claws!!  ", "paws-claws"),
        ("Café   Pets", "cafe-pets"),
        ("🐶🐱", "business"),
    ],
)
def test_special_characters_and_spaces(make_business, name, expected):
    assert make_business(name).slug == expected


def test_duplicate_names_get_numbered_slugs(make_business, another_vendor):
    first = make_business("Bam Bam Pawws")
    second = make_business("Bam Bam Pawws", owner=another_vendor)

    assert first.slug == "bam-bam-pawws"
    assert second.slug == "bam-bam-pawws-2"


def test_a_name_that_looks_like_a_business_id_gets_a_safe_slug(make_business):
    business = make_business(str(uuid.uuid4()))

    assert business.slug.endswith("-shop")
    with pytest.raises(ValueError):
        uuid.UUID(business.slug)


def test_very_long_names_fit_the_slug_field(make_business):
    assert len(make_business("a" * 150).slug) <= 160


def test_renaming_a_business_keeps_its_slug(make_business):
    business = make_business("Old Name")

    business.name = "Brand New Name"
    business.save()
    business.refresh_from_db()

    assert business.slug == "old-name"


def test_public_lookup_by_slug_works_without_login(api_client, make_business):
    business = make_business("Bam Bam Pawws")

    response = api_client.get(slug_url("bam-bam-pawws"))

    assert response.status_code == status.HTTP_200_OK
    assert str(response.data["id"]) == str(business.id)
    assert response.data["slug"] == "bam-bam-pawws"
    assert response.data["name"] == "Bam Bam Pawws"


def test_slug_lookup_returns_the_same_payload_as_id_lookup(
    api_client, make_business
):
    business = make_business("Bam Bam Pawws")

    by_slug = api_client.get(slug_url(business.slug)).json()
    by_id = api_client.get(
        reverse("business-public-detail", kwargs={"pk": business.id})
    ).json()

    assert by_slug == by_id


def test_unknown_slug_returns_404(api_client):
    response = api_client.get(slug_url("no-such-shop"))

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    "extra",
    [
        {"verification_status": Business.VerificationStatus.PENDING},
        {"is_active": False},
    ],
)
def test_unapproved_or_inactive_business_is_not_found_by_slug(
    api_client, make_business, extra
):
    business = make_business("Hidden Shop", **extra)

    response = api_client.get(slug_url(business.slug))

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_uuid_lookup_still_works(api_client, make_business):
    business = make_business("Bam Bam Pawws")

    response = api_client.get(
        reverse("business-public-detail", kwargs={"pk": business.id})
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["slug"] == business.slug


def test_public_list_includes_slugs(api_client, make_business):
    make_business("Bam Bam Pawws")

    response = api_client.get(reverse("business-public-list"))

    data = response.json()
    results = data["results"] if isinstance(data, dict) else data
    assert [item["slug"] for item in results] == ["bam-bam-pawws"]


def test_backfill_gives_existing_businesses_slugs(make_business, another_vendor):
    first = make_business("Bam Bam Pawws")
    second = make_business("Bam Bam Pawws", owner=another_vendor)
    for business in Business.objects.all():
        Business.objects.filter(pk=business.pk).update(slug=f"tmp-{business.pk}")

    migration = importlib.import_module(
        "businesses.migrations.0011_backfill_business_slugs"
    )
    migration.backfill_slugs(apps, None)

    first.refresh_from_db()
    second.refresh_from_db()
    assert first.slug == "bam-bam-pawws"
    assert second.slug == "bam-bam-pawws-2"
