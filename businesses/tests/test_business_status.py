import pytest
from django.urls import reverse
from rest_framework import status

from audit.models import AuditLog
from businesses.models import Business


@pytest.mark.django_db
class TestVendorBusinessStatus:
    def url(self, business):
        return reverse("business-status", kwargs={"pk": business.pk})

    def test_vendor_can_deactivate_own_business(self, api_client, vendor, business):
        api_client.force_authenticate(user=vendor)
        original_verification = business.verification_status

        response = api_client.patch(
            self.url(business),
            {"is_active": False},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_200_OK
        assert response.data["is_active"] is False
        assert business.is_active is False
        assert business.verification_status == original_verification

    def test_vendor_can_activate_approved_business(
        self, api_client, vendor, business
    ):
        business.verification_status = Business.VerificationStatus.APPROVED
        business.is_active = False
        business.save()

        api_client.force_authenticate(user=vendor)

        response = api_client.patch(
            self.url(business),
            {"is_active": True},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_200_OK
        assert business.is_active is True
        assert business.verification_status == Business.VerificationStatus.APPROVED

    def test_vendor_cannot_activate_unapproved_business(
        self, api_client, vendor, business
    ):
        api_client.force_authenticate(user=vendor)

        response = api_client.patch(
            self.url(business),
            {"is_active": True},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert business.is_active is True

    @pytest.mark.parametrize(
        "verification_status",
        [
            Business.VerificationStatus.SUSPENDED,
            Business.VerificationStatus.REJECTED,
        ],
    )
    def test_vendor_cannot_reactivate_suspended_or_rejected_business(
        self, api_client, vendor, business, verification_status
    ):
        business.verification_status = verification_status
        business.is_active = False
        business.save()

        api_client.force_authenticate(user=vendor)

        response = api_client.patch(
            self.url(business),
            {"is_active": True},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert business.is_active is False
        assert business.verification_status == verification_status

    def test_vendor_cannot_change_another_vendors_business(
        self, api_client, another_vendor, business
    ):
        api_client.force_authenticate(user=another_vendor)

        response = api_client.patch(
            self.url(business),
            {"is_active": False},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert business.is_active is True

    def test_customer_cannot_change_business_status(
        self, api_client, customer, business
    ):
        api_client.force_authenticate(user=customer)

        response = api_client.patch(
            self.url(business),
            {"is_active": False},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert business.is_active is True

    def test_vendor_must_send_boolean_status(self, api_client, vendor, business):
        api_client.force_authenticate(user=vendor)

        response = api_client.patch(
            self.url(business),
            {"is_active": "not-a-boolean"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestAdminBusinessStatus:
    def url(self, business):
        return reverse("business-admin-status", kwargs={"pk": business.pk})

    def test_admin_can_deactivate_business(
        self, api_client, admin, business
    ):
        business.verification_status = Business.VerificationStatus.APPROVED
        business.save()

        api_client.force_authenticate(user=admin)

        response = api_client.patch(
            self.url(business),
            {"is_active": False},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_200_OK
        assert business.is_active is False
        assert business.verification_status == Business.VerificationStatus.APPROVED

        audit_entry = AuditLog.objects.get(
            action="business.deactivated",
            target_id=str(business.pk),
        )
        assert audit_entry.actor == admin
        assert audit_entry.details == {
            "previous_is_active": True,
            "new_is_active": False,
        }

    def test_admin_can_activate_approved_business(
        self, api_client, admin, business
    ):
        business.verification_status = Business.VerificationStatus.APPROVED
        business.is_active = False
        business.save()

        api_client.force_authenticate(user=admin)

        response = api_client.patch(
            self.url(business),
            {"is_active": True},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_200_OK
        assert business.is_active is True
        assert business.verification_status == Business.VerificationStatus.APPROVED

        assert AuditLog.objects.filter(
            action="business.activated",
            target_id=str(business.pk),
            actor=admin,
        ).exists()

    def test_admin_cannot_reactivate_suspended_business(
        self, api_client, admin, business
    ):
        business.verification_status = Business.VerificationStatus.SUSPENDED
        business.is_active = False
        business.save()

        api_client.force_authenticate(user=admin)

        response = api_client.patch(
            self.url(business),
            {"is_active": True},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert business.is_active is False
        assert business.verification_status == Business.VerificationStatus.SUSPENDED

    def test_admin_cannot_reactivate_rejected_business(
        self, api_client, admin, business
    ):
        business.verification_status = Business.VerificationStatus.REJECTED
        business.is_active = False
        business.save()

        api_client.force_authenticate(user=admin)

        response = api_client.patch(
            self.url(business),
            {"is_active": True},
            format="json",
        )

        business.refresh_from_db()

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert business.is_active is False
        assert business.verification_status == Business.VerificationStatus.REJECTED

    def test_vendor_cannot_use_admin_status_endpoint(
        self, api_client, vendor, business
    ):
        api_client.force_authenticate(user=vendor)

        response = api_client.patch(
            self.url(business),
            {"is_active": False},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        business.refresh_from_db()
        assert business.is_active is True
