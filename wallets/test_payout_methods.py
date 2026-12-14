from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from audit.models import AuditLog

from .crypto import decrypt, encrypt
from .models import PayoutMethod

KEY = Fernet.generate_key().decode()
OLD_KEY = Fernet.generate_key().decode()

MOBILE = {
    "kind": "MOBILE_MONEY",
    "provider": "MTN",
    "account_name": "Jane Doe",
    "account_number": "0772123456",
}
BANK = {
    "kind": "BANK",
    "provider": "Example Bank",
    "account_name": "Jane Doe",
    "account_number": "9030012345678",
}


def make_user(username, role):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="TestPassword123!",
        role=role,
    )


class CryptoTests(SimpleTestCase):
    def test_round_trip_hides_the_plain_text(self):
        with override_settings(WALLET_ENCRYPTION_KEYS=(KEY,)):
            token = encrypt("0772123456")

            self.assertNotIn("0772123456", token)
            self.assertEqual(decrypt(token), "0772123456")

    def test_an_old_key_still_decrypts_after_rotation(self):
        with override_settings(WALLET_ENCRYPTION_KEYS=(OLD_KEY,)):
            token = encrypt("0772123456")

        with override_settings(WALLET_ENCRYPTION_KEYS=(KEY, OLD_KEY)):
            self.assertEqual(decrypt(token), "0772123456")

    def test_a_missing_key_fails_loudly(self):
        with override_settings(WALLET_ENCRYPTION_KEYS=()), self.assertRaises(
            ImproperlyConfigured
        ):
            encrypt("0772123456")


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class PayoutMethodApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor = make_user("payout_vendor", User.Role.VENDOR)
        cls.other_vendor = make_user("payout_other", User.Role.VENDOR)
        cls.customer = make_user("payout_customer", User.Role.CUSTOMER)

    def setUp(self):
        self.client.force_authenticate(user=self.vendor)

    def create(self, payload):
        return self.client.post(reverse("vendor-payout-methods"), payload, format="json")

    def detail(self, pk):
        return reverse("vendor-payout-method-detail", kwargs={"pk": pk})

    def test_only_vendors_can_use_payout_methods(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(reverse("vendor-payout-methods")).status_code, 401)

        self.client.force_authenticate(user=self.customer)
        self.assertEqual(self.client.get(reverse("vendor-payout-methods")).status_code, 403)

    def test_create_returns_masked_details_only(self):
        response = self.create(MOBILE)

        self.assertEqual(response.status_code, 201)
        self.assertNotIn("account_number", response.data)
        self.assertEqual(response.data["masked_account"], "****3456")
        stored = PayoutMethod.objects.get(pk=response.data["id"])
        self.assertNotIn("0772123456", stored.account_number_encrypted)
        self.assertEqual(stored.account_number, "0772123456")

    def test_list_is_masked_too(self):
        self.create(BANK)

        response = self.client.get(reverse("vendor-payout-methods"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["masked_account"], "****5678")
        self.assertNotIn("9030012345678", str(response.data))

    def test_first_method_is_the_default_and_the_second_is_not(self):
        first = self.create(MOBILE)
        second = self.create(BANK)

        self.assertTrue(first.data["is_default"])
        self.assertFalse(second.data["is_default"])

    def test_choosing_a_new_default_moves_the_flag(self):
        first = self.create(MOBILE)
        second = self.create(BANK)

        response = self.client.patch(
            self.detail(second.data["id"]), {"is_default": True}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(PayoutMethod.objects.get(pk=second.data["id"]).is_default)
        self.assertFalse(PayoutMethod.objects.get(pk=first.data["id"]).is_default)

    def test_the_default_cannot_be_switched_off_directly(self):
        first = self.create(MOBILE)

        response = self.client.patch(
            self.detail(first.data["id"]), {"is_default": False}, format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_mobile_money_needs_a_known_network(self):
        response = self.create({**MOBILE, "provider": "Vodafone"})

        self.assertEqual(response.status_code, 400)
        self.assertIn("provider", response.data)

    def test_number_formats_are_checked(self):
        self.assertEqual(self.create({**MOBILE, "account_number": "abc"}).status_code, 400)
        self.assertEqual(self.create({**BANK, "account_number": "123"}).status_code, 400)

    def test_a_vendor_can_save_at_most_five_methods(self):
        for _ in range(5):
            self.assertEqual(self.create(MOBILE).status_code, 201)

        self.assertEqual(self.create(MOBILE).status_code, 400)

    def test_update_keeps_the_number_unless_a_new_one_is_sent(self):
        created = self.create(MOBILE)
        url = self.detail(created.data["id"])

        self.client.patch(url, {"account_name": "Jane D"}, format="json")
        stored = PayoutMethod.objects.get(pk=created.data["id"])
        self.assertEqual(stored.account_name, "Jane D")
        self.assertEqual(stored.account_number, "0772123456")

        self.client.patch(url, {"account_number": "0701234567"}, format="json")
        stored.refresh_from_db()
        self.assertEqual(stored.account_number, "0701234567")
        self.assertEqual(stored.last_digits, "4567")

    def test_changing_the_type_needs_a_new_number(self):
        created = self.create(MOBILE)

        response = self.client.patch(
            self.detail(created.data["id"]), {"kind": "BANK"}, format="json"
        )

        self.assertEqual(response.status_code, 400)

    def test_other_vendors_methods_are_hidden(self):
        created = self.create(MOBILE)
        self.client.force_authenticate(user=self.other_vendor)

        listing = self.client.get(reverse("vendor-payout-methods"))
        one = self.client.get(self.detail(created.data["id"]))

        self.assertEqual(listing.data, [])
        self.assertEqual(one.status_code, 404)

    def test_deleting_the_default_promotes_another_method(self):
        first = self.create(MOBILE)
        second = self.create(BANK)

        response = self.client.delete(self.detail(first.data["id"]))

        self.assertEqual(response.status_code, 204)
        self.assertTrue(PayoutMethod.objects.get(pk=second.data["id"]).is_default)

    def test_audit_entries_never_hold_the_account_number(self):
        created = self.create(MOBILE)
        self.client.patch(
            self.detail(created.data["id"]), {"account_number": "0701234567"}, format="json"
        )
        self.client.delete(self.detail(created.data["id"]))

        entries = AuditLog.objects.filter(action__startswith="payout_method.")

        self.assertEqual(
            sorted(entry.action for entry in entries),
            ["payout_method.created", "payout_method.deleted", "payout_method.updated"],
        )
        for entry in entries:
            text = f"{entry.details} {entry.target_label}"
            self.assertNotIn("0772123456", text)
            self.assertNotIn("0701234567", text)
