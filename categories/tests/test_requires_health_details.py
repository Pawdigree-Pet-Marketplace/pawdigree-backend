import pytest
from django.urls import reverse
from rest_framework import status

from categories.models import Category


def get_results(response):
    """Support paginated and non-paginated API responses."""
    if isinstance(response.data, dict):
        return response.data["results"]

    return response.data


def make_category(name="Vet Check-up", **extra):
    return Category.objects.create(name=name, kind=Category.Kind.SERVICES, **extra)


@pytest.mark.django_db
class TestRequiresHealthDetails:
    def test_flag_defaults_to_false(self, api_client, admin):
        api_client.force_authenticate(user=admin)

        response = api_client.post(
            reverse("category-list"),
            {"name": "Grooming", "kind": Category.Kind.SERVICES},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["requires_health_details"] is False

    def test_admin_can_create_a_category_with_the_flag(self, api_client, admin):
        api_client.force_authenticate(user=admin)

        response = api_client.post(
            reverse("category-list"),
            {
                "name": "Vaccination",
                "kind": Category.Kind.SERVICES,
                "requires_health_details": True,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["requires_health_details"] is True
        assert Category.objects.get(name="Vaccination").requires_health_details

    def test_admin_can_switch_the_flag_on_later(self, api_client, admin):
        category = make_category()
        api_client.force_authenticate(user=admin)

        response = api_client.patch(
            reverse("category-detail", kwargs={"pk": category.pk}),
            {"requires_health_details": True},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        category.refresh_from_db()
        assert category.requires_health_details is True

    def test_public_list_shows_the_flag(self, api_client):
        make_category("Treatment", requires_health_details=True)
        make_category("Grooming")

        response = api_client.get(reverse("category-public-list"))

        assert response.status_code == status.HTTP_200_OK
        flags = {
            item["name"]: item["requires_health_details"]
            for item in get_results(response)
        }
        assert flags["Treatment"] is True
        assert flags["Grooming"] is False

    def test_vendor_cannot_change_the_flag(self, api_client, vendor):
        category = make_category()
        api_client.force_authenticate(user=vendor)

        response = api_client.patch(
            reverse("category-detail", kwargs={"pk": category.pk}),
            {"requires_health_details": True},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        category.refresh_from_db()
        assert category.requires_health_details is False

    def test_customer_cannot_change_the_flag(self, api_client, customer):
        category = make_category()
        api_client.force_authenticate(user=customer)

        response = api_client.patch(
            reverse("category-detail", kwargs={"pk": category.pk}),
            {"requires_health_details": True},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        category.refresh_from_db()
        assert category.requires_health_details is False

    def test_anonymous_user_cannot_change_the_flag(self, api_client):
        category = make_category()

        response = api_client.patch(
            reverse("category-detail", kwargs={"pk": category.pk}),
            {"requires_health_details": True},
            format="json",
        )

        assert response.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        )
        category.refresh_from_db()
        assert category.requires_health_details is False
