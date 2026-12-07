from types import SimpleNamespace

from django.core import mail
from django.test import TestCase, override_settings

from pets.emails import send_pet_listing_approved_email

ASSETS_URL = "https://assets.test/email"
EXPECTED_ASSETS = (
    "header-wave-with-logo.png",
    "pawprints.png",
    "coral-underline.png",
    "footer-paw.png",
)


@override_settings(
    FRONTEND_URL="https://frontend.test/",
    EMAIL_ASSETS_URL=ASSETS_URL,
)
class PetListingApprovedEmailTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.vendor = SimpleNamespace(
            username="pawsome_vendor",
            email="vendor@example.com",
        )
        self.pet = SimpleNamespace(
            pk=42,
            name="Milo",
            vendor=self.vendor,
        )
        self.dashboard_url = "https://frontend.test/vendor/dashboard"

    def send_email(self):
        self.assertTrue(send_pet_listing_approved_email(self.pet))
        self.assertEqual(len(mail.outbox), 1)
        return mail.outbox[0]

    def test_sends_expected_subject_recipient_and_alternatives(self):
        email = self.send_email()

        self.assertEqual(email.subject, "Your pet listing is approved!")
        self.assertEqual(email.to, [self.vendor.email])
        self.assertIn("Hi @pawsome_vendor,", email.body)
        self.assertIn("Milo", email.body)
        self.assertEqual(len(email.alternatives), 1)

        html_content, content_type = email.alternatives[0]
        self.assertEqual(content_type, "text/html")
        self.assertIn("Hi @pawsome_vendor,", html_content)
        self.assertIn("Milo", html_content)
        self.assertEqual(email.message().get_content_type(), "multipart/alternative")

    def test_dashboard_url_is_in_both_bodies_and_instruction_precedes_cta(self):
        email = self.send_email()
        html_content = email.alternatives[0][0]

        self.assertEqual(
            self.dashboard_url,
            f"https://frontend.test/vendor/dashboard",
        )
        self.assertIn(self.dashboard_url, email.body)
        self.assertIn(self.dashboard_url, html_content)
        self.assertIn("You can visit your vendor dashboard", email.body)
        self.assertIn("You can visit your vendor dashboard", html_content)
        self.assertIn("Visit Vendor Dashboard", html_content)
        self.assertLess(
            html_content.index("You can visit your vendor dashboard"),
            html_content.index(f'href="{self.dashboard_url}"'),
        )

    def test_html_uses_public_brand_assets_without_inline_images(self):
        email = self.send_email()
        html_content = email.alternatives[0][0]

        for asset_name in EXPECTED_ASSETS:
            with self.subTest(asset=asset_name):
                self.assertIn(f"{ASSETS_URL}/{asset_name}", html_content)

        self.assertEqual(email.attachments, [])
        self.assertNotIn("cid:", html_content.lower())
        self.assertNotIn("data:image", html_content.lower())
        self.assertNotIn("<svg", html_content.lower())
