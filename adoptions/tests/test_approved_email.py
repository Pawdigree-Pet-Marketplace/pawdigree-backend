from html import unescape

from django.conf import settings
from django.core import mail
from django.test import TestCase, override_settings

from accounts.models import User
from adoptions.emails import send_adoption_application_approved_email
from adoptions.models import AdoptionApplication
from businesses.models import Business
from pets.models import Pet


@override_settings(
    FRONTEND_URL="https://configured-frontend.example/",
    EMAIL_ASSETS_URL="https://assets.test/email",
)
class AdoptionApplicationApprovedEmailTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.customer = User.objects.create_user(
            username="adoption_customer",
            email="customer@example.com",
            password="TestPassword123!",
            role=User.Role.CUSTOMER,
            first_name="Casey",
        )
        self.vendor = User.objects.create_user(
            username="adoption_vendor",
            email="vendor@example.com",
            password="TestPassword123!",
            role=User.Role.VENDOR,
        )
        self.business = Business.objects.create(
            vendor=self.vendor,
            name="Happy Paws",
            description="Pet adoption services.",
            contact="0700000000",
            email="business@example.com",
            address="Kampala Road",
            city_district="Kampala",
            business_type=Business.BusinessType.PET_SALE_ADOPTION,
            verification_status=Business.VerificationStatus.APPROVED,
        )
        self.pet = Pet.objects.create(
            vendor=self.vendor,
            business=self.business,
            name="Milo",
            age=6,
            gender=Pet.Gender.MALE,
            size=Pet.Size.MEDIUM,
            approved=True,
        )
        self.application = AdoptionApplication.objects.create(
            pet=self.pet,
            customer=self.customer,
            home_type=AdoptionApplication.HomeType.HOUSE,
            previous_pet_experience=AdoptionApplication.Experience.SOME,
            message="I have experience caring for dogs.",
        )
        self.request_url = (
            f"{settings.FRONTEND_URL.rstrip('/')}/customer/adoption"
            f"?view=requests&request={self.application.application_id}"
        )

    def send_email(self):
        send_adoption_application_approved_email(self.application)
        self.assertEqual(len(mail.outbox), 1)
        return mail.outbox[0]

    def test_email_is_sent_to_customer_and_contains_approved_copy(self):
        email = self.send_email()

        self.assertEqual(email.to, [self.customer.email])
        self.assertNotIn(self.vendor.email, email.to)
        self.assertEqual(len(email.alternatives), 1)

        html_content, content_type = email.alternatives[0]
        self.assertEqual(content_type, "text/html")
        self.assertEqual(email.message().get_content_type(), "multipart/alternative")

        approved_copy = (
            "We have some lovely news!",
            f"Your adoption request for {self.pet.name} has been approved by the vendor.",
            "View Adoption Request",
            "A lovely next step!",
            "sign in",
            "request details",
            "We hope this is the beginning of a wonderful journey together!",
            "Thank you for choosing Pawdigree.",
            "The Pawdigree Team",
            "Everything Pets, All in One Place.",
        )
        for body in (email.body, unescape(html_content)):
            normalized_body = body.casefold()
            for phrase in approved_copy:
                with self.subTest(body="html" if body != email.body else "text", phrase=phrase):
                    self.assertIn(phrase.casefold(), normalized_body)

        self.assertIn(self.pet.name, email.body)
        self.assertIn(self.pet.name, unescape(html_content))

    def test_greeting_uses_customer_first_name(self):
        email = self.send_email()
        html_content = email.alternatives[0][0]

        self.assertIn("Hi Casey,", email.body)
        self.assertIn("Hi Casey,", html_content)

    def test_greeting_falls_back_to_username(self):
        self.customer.first_name = ""
        self.customer.save(update_fields=["first_name"])

        email = self.send_email()
        html_content = email.alternatives[0][0]

        self.assertIn("Hi adoption_customer,", email.body)
        self.assertIn("Hi adoption_customer,", html_content)

    def test_greeting_falls_back_to_there_when_name_and_username_are_blank(self):
        self.customer.first_name = ""
        self.customer.username = ""
        self.customer.save(update_fields=["first_name", "username"])

        email = self.send_email()
        html_content = email.alternatives[0][0]

        self.assertIn("Hi there,", email.body)
        self.assertIn("Hi there,", html_content)

    def test_cta_links_to_this_application_using_frontend_url(self):
        email = self.send_email()
        html_content = email.alternatives[0][0]

        self.assertIn(self.request_url, email.body)
        self.assertIn(self.request_url, unescape(html_content))
        self.assertIn(str(self.application.application_id), email.body)
        self.assertIn(str(self.application.application_id), unescape(html_content))