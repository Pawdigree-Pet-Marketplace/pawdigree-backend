from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from cart.tests.helpers import make_business, make_user

from ..models import BusinessDocument
from ..serializers import clean_filename

PDF = b"%PDF-1.4\n%test\n"


def pdf(name="Trading Licence 2026.pdf"):
    return SimpleUploadedFile(name, PDF, content_type="application/pdf")


class DocumentBase(TestCase):
    def setUp(self):
        self.vendor = make_user("docvendor", User.Role.VENDOR)
        self.other_vendor = make_user("docvendor2", User.Role.VENDOR)
        self.customer = make_user("doccustomer", User.Role.CUSTOMER)
        self.admin = make_user("docadmin", User.Role.ADMIN)
        self.business = make_business(self.vendor, name="Doc Shop")
        self.addCleanup(self.remove_files)

    def remove_files(self):
        for document in BusinessDocument.objects.all():
            document.file.delete(save=False)

    def api(self, user=None):
        client = APIClient()
        if user:
            client.force_authenticate(user)
        return client

    def make_document(self, filename="Trading Licence 2026.pdf", original_filename=None, **extra):
        return BusinessDocument.objects.create(
            business=self.business,
            uploaded_by=self.vendor,
            file=pdf(filename),
            original_filename=filename if original_filename is None else original_filename,
            **extra,
        )

    def download_url(self, document):
        return reverse("business-document-download", kwargs={"document_id": document.pk})


class OriginalFilenameTests(DocumentBase):
    def test_upload_stores_and_returns_the_original_name(self):
        response = self.api(self.vendor).post(
            reverse("business-document-upload"),
            {
                "business": str(self.business.pk),
                "document_type": "REGISTRATION",
                "file": pdf("My Licence (final).pdf"),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["original_filename"], "My Licence (final).pdf")
        document = BusinessDocument.objects.get(pk=response.data["document_id"])
        self.assertEqual(document.original_filename, "My Licence (final).pdf")

    def test_the_vendor_list_shows_the_original_name_and_file_details(self):
        document = self.make_document("Tax Return 2026.pdf")

        response = self.api(self.vendor).get(
            reverse("business-document-list", kwargs={"business_id": self.business.pk})
        )

        self.assertEqual(response.status_code, 200)
        row = response.data[0] if isinstance(response.data, list) else response.data["results"][0]
        self.assertEqual(row["original_filename"], "Tax Return 2026.pdf")
        self.assertEqual(row["content_type"], "application/pdf")
        self.assertEqual(row["size_bytes"], len(PDF))
        self.assertEqual(row["download_url"], self.download_url(document))
        self.assertEqual(row["preview_url"], self.download_url(document) + "?disposition=inline")

    def test_older_documents_without_a_stored_name_get_a_readable_one(self):
        self.make_document("x.pdf", original_filename="", document_type="TAX")
        response = self.api(self.vendor).get(
            reverse("business-document-list", kwargs={"business_id": self.business.pk})
        )
        row = response.data[0] if isinstance(response.data, list) else response.data["results"][0]
        self.assertEqual(row["original_filename"], "Tax Records.pdf")

    def test_resubmitting_stores_the_new_original_name(self):
        old = self.make_document(
            review_status=BusinessDocument.ReviewStatus.CHANGES_REQUESTED
        )
        response = self.api(self.vendor).post(
            reverse("business-document-resubmit", kwargs={"document_id": old.pk}),
            {"file": pdf("Corrected Licence.pdf")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["original_filename"], "Corrected Licence.pdf")

    def test_clean_filename(self):
        self.assertEqual(clean_filename("../../etc/passwd.pdf"), "passwd.pdf")
        self.assertEqual(clean_filename("C:\\docs\\licence.pdf"), "licence.pdf")
        self.assertEqual(clean_filename("a\x00b\n.pdf"), "ab.pdf")
        long_name = "x" * 400 + ".pdf"
        cleaned = clean_filename(long_name)
        self.assertEqual(len(cleaned), 255)
        self.assertTrue(cleaned.endswith(".pdf"))


class DocumentDownloadAccessTests(DocumentBase):
    def test_the_owning_vendor_can_download_with_the_original_name(self):
        document = self.make_document("Trading Licence 2026.pdf")

        response = self.api(self.vendor).get(self.download_url(document))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("Trading Licence 2026.pdf", response["Content-Disposition"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))

    def test_inline_preview(self):
        document = self.make_document()

        response = self.api(self.vendor).get(self.download_url(document), {"disposition": "inline"})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("inline"))
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_an_unknown_disposition_falls_back_to_download(self):
        document = self.make_document()
        response = self.api(self.vendor).get(self.download_url(document), {"disposition": "weird"})
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))

    def test_admins_can_still_open_any_document(self):
        document = self.make_document()
        self.assertEqual(self.api(self.admin).get(self.download_url(document)).status_code, 200)

    def test_another_vendor_cannot_open_it(self):
        document = self.make_document()
        self.assertEqual(self.api(self.other_vendor).get(self.download_url(document)).status_code, 404)

    def test_a_customer_cannot_open_it(self):
        document = self.make_document()
        self.assertEqual(self.api(self.customer).get(self.download_url(document)).status_code, 404)

    def test_anonymous_gets_401(self):
        document = self.make_document()
        self.assertEqual(self.api().get(self.download_url(document)).status_code, 401)

    def test_a_missing_file_is_404_with_a_clear_message(self):
        document = self.make_document()
        document.file.delete(save=False)
        response = self.api(self.vendor).get(self.download_url(document))
        self.assertEqual(response.status_code, 404)