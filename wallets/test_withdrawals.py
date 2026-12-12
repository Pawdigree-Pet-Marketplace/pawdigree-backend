from decimal import Decimal

from cryptography.fernet import Fernet
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from audit.models import AuditLog
from businesses.models import Business

from .models import PayoutMethod, WalletEntry, WalletSettings, Withdrawal
from .services import wallet_balances
from .withdrawal_services import request_withdrawal

KEY = Fernet.generate_key().decode()
T = WalletEntry.Type
S = WalletEntry.Status


def make_user(username, role):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="TestPassword123!",
        role=role,
    )


def make_business(vendor, name, number):
    return Business.objects.create(
        vendor=vendor,
        name=name,
        description="Withdrawal tests",
        contact=f"+2567000000{number}",
        email=f"withdraw_{number}@example.com",
        address="Kampala",
        city_district="Central",
    )


def make_method(vendor, number="0772123456", default=True, provider="MTN"):
    method = PayoutMethod(
        vendor=vendor,
        kind=PayoutMethod.Kind.MOBILE_MONEY,
        provider=provider,
        account_name="Test Vendor",
        is_default=default,
    )
    method.set_account_number(number)
    method.save()
    return method


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class WithdrawalTests(APITestCase):
    @staticmethod
    def add(business, net, entry_type=T.EARNING, status=S.AVAILABLE):
        net = Decimal(net)
        return WalletEntry.objects.create(
            vendor=business.vendor,
            business=business,
            entry_type=entry_type,
            status=status,
            gross_amount=net if entry_type == T.EARNING else Decimal("0.00"),
            net_amount=net,
        )

    @classmethod
    def setUpTestData(cls):
        cls.vendor = make_user("withdraw_vendor", User.Role.VENDOR)
        cls.other_vendor = make_user("withdraw_other", User.Role.VENDOR)
        cls.customer = make_user("withdraw_customer", User.Role.CUSTOMER)
        cls.business = make_business(cls.vendor, "Withdraw One", 41)
        cls.second_business = make_business(cls.vendor, "Withdraw Two", 42)
        cls.other_business = make_business(cls.other_vendor, "Withdraw Other", 43)
        cls.add(cls.business, "100000.00")
        cls.add(cls.second_business, "30000.00")
        cls.add(cls.other_business, "80000.00")

    def setUp(self):
        self.method = make_method(self.vendor)
        self.client.force_authenticate(user=self.vendor)

    def set_minimum(self, amount):
        row = WalletSettings.load()
        row.min_withdrawal_amount = Decimal(amount)
        row.save()

    def post(self, **data):
        return self.client.post(reverse("vendor-withdrawals"), data, format="json")

    def ask(self, business=None, amount="60000.00", **extra):
        business = business or self.business
        return self.post(business=str(business.pk), amount=amount, **extra)

    def available(self, business=None):
        return wallet_balances(self.vendor, business)["available"]

    def reservations(self):
        return WalletEntry.objects.filter(entry_type=T.WITHDRAWAL).count()

    def test_only_vendors_can_use_withdrawals(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(reverse("vendor-withdrawals")).status_code, 401)

        self.client.force_authenticate(user=self.customer)
        self.assertEqual(self.client.get(reverse("vendor-withdrawals")).status_code, 403)
        self.assertEqual(self.ask().status_code, 403)

    def test_a_request_reserves_the_money_at_once(self):
        response = self.ask(amount="60000.00")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "REQUESTED")
        self.assertEqual(self.available(self.business), Decimal("40000.00"))
        self.assertEqual(self.available(), Decimal("70000.00"))
        entry = WalletEntry.objects.get(withdrawal_id=response.data["id"])
        self.assertEqual(entry.entry_type, T.WITHDRAWAL)
        self.assertEqual(entry.status, S.AVAILABLE)
        self.assertEqual(entry.net_amount, Decimal("-60000.00"))
        self.assertEqual(entry.business, self.business)

    def test_the_response_never_shows_the_account_number(self):
        response = self.ask()

        self.assertEqual(response.data["masked_account"], "****3456")
        self.assertNotIn("account_number", response.data)
        self.assertNotIn("0772123456", str(response.data))

    def test_the_default_method_is_used_unless_another_is_chosen(self):
        other = make_method(self.vendor, "0701234567", default=False, provider="AIRTEL")

        first = self.ask(amount="50000.00")
        self.assertEqual(Withdrawal.objects.get(pk=first.data["id"]).payout_method, self.method)

        self.set_minimum("10000.00")
        second = self.ask(self.second_business, amount="20000.00", payout_method=other.pk)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.data["payout_provider"], "AIRTEL")
        self.assertEqual(second.data["masked_account"], "****4567")

    def test_payout_details_are_copied_and_survive_deleting_the_method(self):
        response = self.ask()

        self.method.delete()

        withdrawal = Withdrawal.objects.get(pk=response.data["id"])
        self.assertIsNone(withdrawal.payout_method)
        self.assertEqual(withdrawal.account_number, "0772123456")
        self.assertEqual(withdrawal.masked_account, "****3456")

    def test_another_vendors_payout_method_is_refused(self):
        theirs = make_method(self.other_vendor, "0755555555")

        response = self.ask(payout_method=theirs.pk)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.reservations(), 0)

    def test_a_vendor_without_a_payout_method_is_refused(self):
        PayoutMethod.objects.all().delete()

        response = self.ask()

        self.assertEqual(response.status_code, 400)
        self.assertIn("payout_method", response.data)
        self.assertEqual(self.reservations(), 0)

    def test_below_the_minimum_is_refused(self):
        response = self.ask(amount="49999.00")

        self.assertEqual(response.status_code, 400)
        self.assertIn("amount", response.data)
        self.assertEqual(self.reservations(), 0)

    def test_the_minimum_is_an_admin_setting(self):
        self.set_minimum("10000.00")

        self.assertEqual(self.ask(amount="20000.00").status_code, 201)

    def test_more_than_the_business_has_is_refused(self):
        response = self.ask(amount="100000.01")

        self.assertEqual(response.status_code, 400)
        self.assertIn("amount", response.data)
        self.assertEqual(self.reservations(), 0)

    def test_each_business_wallet_stands_alone(self):
        self.set_minimum("10000.00")

        response = self.ask(self.second_business, amount="40000.00")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.available(), Decimal("130000.00"))

    def test_a_negative_wallet_blocks_withdrawals(self):
        self.set_minimum("10000.00")
        self.add(self.business, "-150000.00", entry_type=T.REFUND_DEDUCTION)

        response = self.ask(self.second_business, amount="20000.00")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.reservations(), 0)

    def test_only_one_open_request_per_business(self):
        self.set_minimum("10000.00")
        self.assertEqual(self.ask(amount="50000.00").status_code, 201)

        again = self.ask(amount="50000.00")
        other = self.ask(self.second_business, amount="20000.00")

        self.assertEqual(again.status_code, 400)
        self.assertEqual(Withdrawal.objects.filter(business=self.business).count(), 1)
        self.assertEqual(other.status_code, 201)

    def test_a_new_request_is_allowed_once_the_earlier_one_is_closed(self):
        first = self.ask(amount="50000.00")
        Withdrawal.objects.filter(pk=first.data["id"]).update(status="REJECTED")

        self.assertEqual(self.ask(amount="50000.00").status_code, 201)

    def test_a_business_that_is_not_mine_is_refused(self):
        response = self.ask(self.other_business)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.reservations(), 0)

    def test_bad_input_is_rejected(self):
        for payload in (
            {"business": str(self.business.pk), "amount": "abc"},
            {"business": str(self.business.pk), "amount": "0"},
            {"business": str(self.business.pk), "amount": "60000.123"},
            {"business": "nope", "amount": "60000.00"},
            {"amount": "60000.00"},
        ):
            self.assertEqual(self.post(**payload).status_code, 400, payload)
        self.assertEqual(self.reservations(), 0)

    def test_the_list_and_detail_are_private_and_filterable(self):
        self.set_minimum("10000.00")
        mine = self.ask(amount="50000.00")
        self.ask(self.second_business, amount="20000.00")
        make_method(self.other_vendor, "0755555555")
        theirs = request_withdrawal(self.other_vendor, self.other_business, Decimal("50000.00"))

        listing = self.client.get(reverse("vendor-withdrawals"))
        by_business = self.client.get(
            reverse("vendor-withdrawals"), {"business": str(self.second_business.pk)}
        )
        by_status = self.client.get(reverse("vendor-withdrawals"), {"status": "PAID"})
        own = self.client.get(reverse("vendor-withdrawal-detail", kwargs={"pk": mine.data["id"]}))
        foreign = self.client.get(reverse("vendor-withdrawal-detail", kwargs={"pk": theirs.pk}))

        self.assertEqual(listing.data["count"], 2)
        self.assertEqual(by_business.data["count"], 1)
        self.assertEqual(by_status.data["count"], 0)
        self.assertEqual(own.status_code, 200)
        self.assertEqual(foreign.status_code, 404)

    def test_the_request_is_logged_without_the_account_number(self):
        response = self.ask()

        entry = AuditLog.objects.get(action="withdrawal.requested")
        self.assertEqual(entry.target_id, str(response.data["id"]))
        self.assertEqual(entry.details["amount"], "60000.00")
        self.assertNotIn("0772123456", f"{entry.details} {entry.target_label}")
