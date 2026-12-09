from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from cart.tests.helpers import make_business, make_user
from businesses.models import Business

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
    
    def open_document(self, document, user=None, **params):
        """GET a document and read all of it, which also closes the file.

        Don't call response.close() in a test: it fires request_finished and
        closes the test database connection. Reading the stream through the
        test client closes the file safely.
        """
        response = self.api(user or self.vendor).get(self.download_url(document), params)
        if response.streaming:
            response.body = b"".join(response.streaming_content)
        return response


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

        response = self.open_document(document)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("Trading Licence 2026.pdf", response["Content-Disposition"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertTrue(response.body.startswith(b"%PDF-"))

    def test_inline_preview(self):
        document = self.make_document()

        response = self.open_document(document, disposition="inline")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("inline"))
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_an_unknown_disposition_falls_back_to_download(self):
        document = self.make_document()
        response = self.open_document(document, disposition="weird")
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))

    def test_admins_can_still_open_any_document(self):
        document = self.make_document()
        self.assertEqual(self.open_document(document, user=self.admin).status_code, 200)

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
        
        
class ReplaceDraftDocumentTests(DocumentBase):
    def setUp(self):
        super().setUp()
        self.set_business_status(Business.VerificationStatus.DRAFT)

    def set_business_status(self, value):
        Business.objects.filter(pk=self.business.pk).update(verification_status=value)

    def replace(self, document, user=None, name="Replacement.pdf", content=None):
        file = SimpleUploadedFile(
            name, PDF if content is None else content, content_type="application/pdf"
        )
        return self.api(user or self.vendor).post(
            reverse("business-document-resubmit", kwargs={"document_id": document.pk}),
            {"file": file},
            format="multipart",
        )

    def listed(self):
        response = self.api(self.vendor).get(
            reverse("business-document-list", kwargs={"business_id": self.business.pk})
        )
        return response.data if isinstance(response.data, list) else response.data["results"]

    def test_a_pending_document_on_a_draft_can_be_replaced(self):
        old = self.make_document("Wrong Licence.pdf", document_type="REGISTRATION")

        response = self.replace(old, name="Right Licence.pdf")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["version"], 2)
        self.assertEqual(response.data["review_status"], "PENDING")
        self.assertEqual(response.data["document_type"], "REGISTRATION")
        self.assertEqual(response.data["original_filename"], "Right Licence.pdf")
        old.refresh_from_db()
        self.assertEqual(old.review_status, BusinessDocument.ReviewStatus.SUPERSEDED)
        new = BusinessDocument.objects.get(pk=response.data["document_id"])
        self.assertEqual(new.previous_version_id, old.pk)

    def test_the_list_then_shows_only_the_replacement(self):
        old = self.make_document("Wrong Licence.pdf")
        self.replace(old, name="Right Licence.pdf")
        self.assertEqual(
            [row["original_filename"] for row in self.listed()], ["Right Licence.pdf"]
        )

    def test_replacing_does_not_change_the_business_status(self):
        old = self.make_document()
        self.replace(old)
        self.business.refresh_from_db()
        self.assertEqual(
            self.business.verification_status, Business.VerificationStatus.DRAFT
        )

    def test_a_replacement_can_be_replaced_again(self):
        first = self.replace(self.make_document())
        second_source = BusinessDocument.objects.get(pk=first.data["document_id"])
        second = self.replace(second_source, name="Third.pdf")
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.data["version"], 3)
        self.assertEqual(len(self.listed()), 1)

    def test_types_that_allow_several_files_can_be_replaced_too(self):
        other = self.make_document("Extra.pdf", document_type="OTHER")
        self.assertEqual(self.replace(other).status_code, 201)

    def test_a_submitted_business_cannot_replace_unreviewed_documents(self):
        old = self.make_document()
        self.set_business_status(Business.VerificationStatus.PENDING)

        response = self.replace(old)

        self.assertEqual(response.status_code, 400)
        old.refresh_from_db()
        self.assertEqual(old.review_status, BusinessDocument.ReviewStatus.PENDING)
        self.assertEqual(BusinessDocument.objects.count(), 1)

    def test_an_approved_document_is_not_replaced_silently(self):
        old = self.make_document(review_status=BusinessDocument.ReviewStatus.APPROVED)
        self.assertEqual(self.replace(old).status_code, 400)
        self.assertEqual(BusinessDocument.objects.count(), 1)

    def test_a_document_that_was_already_replaced_cannot_be_replaced_again(self):
        old = self.make_document()
        self.replace(old)
        self.assertEqual(self.replace(old).status_code, 400)

    def test_requested_corrections_still_work_on_a_business_that_is_not_a_draft(self):
        self.set_business_status(Business.VerificationStatus.CHANGES_REQUESTED)
        old = self.make_document(
            review_status=BusinessDocument.ReviewStatus.CHANGES_REQUESTED
        )
        self.assertEqual(self.replace(old).status_code, 201)

    def test_a_bad_file_leaves_the_old_document_untouched(self):
        old = self.make_document()

        response = self.replace(old, name="fake.pdf", content=b"this is not a pdf")

        self.assertEqual(response.status_code, 400)
        old.refresh_from_db()
        self.assertEqual(old.review_status, BusinessDocument.ReviewStatus.PENDING)
        self.assertEqual(BusinessDocument.objects.count(), 1)

    def test_only_the_owning_vendor_can_replace(self):
        old = self.make_document()
        self.assertEqual(self.replace(old, user=self.other_vendor).status_code, 404)
        self.assertEqual(self.replace(old, user=self.customer).status_code, 403)
        url = reverse("business-document-resubmit", kwargs={"document_id": old.pk})
        self.assertEqual(self.api().post(url).status_code, 401)
        self.assertEqual(BusinessDocument.objects.count(), 1)

    def test_can_replace_flag_in_the_list(self):
        self.make_document("Pending.pdf", document_type="REGISTRATION")
        self.make_document(
            "Approved.pdf",
            document_type="TAX",
            review_status=BusinessDocument.ReviewStatus.APPROVED,
        )
        flags = {row["original_filename"]: row["can_replace"] for row in self.listed()}
        self.assertEqual(flags, {"Pending.pdf": True, "Approved.pdf": False})

        self.set_business_status(Business.VerificationStatus.PENDING)
        flags = {row["original_filename"]: row["can_replace"] for row in self.listed()}
        self.assertEqual(flags, {"Pending.pdf": False, "Approved.pdf": False})