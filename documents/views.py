from django.http import FileResponse
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import generics, serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from businesses.models import Business
from accounts.permissions import IsAdmin
from common.permissions import IsVendor

from .models import BusinessDocument, BusinessDocumentReview
from .serializers import (
    BusinessDocumentReadSerializer,
    BusinessDocumentResubmissionSerializer,
    BusinessDocumentReviewInputSerializer,
    BusinessDocumentUploadSerializer,
    clean_filename,
)


@extend_schema(
    tags=["documents"],
    summary="Upload a business verification document",
    description=(
        "Allows an authenticated vendor to upload a document "
        "for a business they own."
    ),
)
class BusinessDocumentUploadView(generics.CreateAPIView):
    serializer_class = BusinessDocumentUploadSerializer
    permission_classes = (IsVendor,)
    parser_classes = (MultiPartParser, FormParser)

    def perform_create(self, serializer):
        serializer.save(
            uploaded_by=self.request.user,
            original_filename=clean_filename(serializer.validated_data["file"].name),
        )


@extend_schema(
    tags=["documents"],
    summary="Retrieve a business's uploaded verification documents",
    description=(
        "Allows a vendor to retrieve the current verification documents "
        "for a business they own, so they can resume onboarding."
    ),
    responses={200: BusinessDocumentReadSerializer(many=True)},
)
class BusinessDocumentListView(generics.ListAPIView):
    serializer_class = BusinessDocumentReadSerializer
    permission_classes = (IsVendor,)

    def get_queryset(self):
        business = get_object_or_404(
            Business,
            pk=self.kwargs["business_id"],
            vendor=self.request.user,
        )

        return (
            BusinessDocument.objects
            .filter(business=business)
            .select_related("business")
            .exclude(
                review_status=BusinessDocument.ReviewStatus.SUPERSEDED
            )
            .order_by("document_type", "-created_at")
        )

@extend_schema(
    tags=["documents"],
    summary="Open or download a business verification document",
    description=(
        "Administrators can open any document. A vendor can open the documents "
        "of their own businesses. Anyone else gets 404. By default the file is "
        "sent as a download; use ?disposition=inline to show it in the browser "
        "(PDF, PNG and JPEG only). The request needs the Authorization header, "
        "so fetch it as a blob rather than pointing an <img> or <iframe> at it."
    ),
    parameters=[
        OpenApiParameter(
            "disposition",
            str,
            enum=["attachment", "inline"],
            description="attachment (default) downloads; inline previews.",
        ),
    ],
    responses={200: {"type": "string", "format": "binary"}},
)
class BusinessDocumentDownloadView(APIView):
    permission_classes = (IsAuthenticated, IsAdmin | IsVendor)

    def get(self, request, document_id):
        documents = BusinessDocument.objects.select_related("business")

        # Admins see every document. Everyone else is limited to their own businesses, so another user's document looks like it doesn't exist.
        if not IsAdmin().has_permission(request, self):
            documents = documents.filter(business__vendor=request.user)

        document = get_object_or_404(documents, document_id=document_id)

        try:
            file = document.file.open("rb")
        except (FileNotFoundError, ValueError):
            # The record exists but its file is gone (for example after a
            # redeploy wiped the disk), or no file was ever attached.
            raise NotFound(
                "This document file is no longer available. "
                "Please ask the vendor to upload it again."
            )

        inline = request.query_params.get("disposition") == "inline"
        response = FileResponse(
            file,
            as_attachment=not inline,
            filename=document.display_filename,
            content_type=document.content_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


@extend_schema(
    tags=["documents"],
    summary="Review a business verification document",
    description=(
        "Allows administrators to approve a document or request corrections. "
        "A correction reason is mandatory when requesting changes. "
        "Every review action is recorded in the document review history."
    ),
    request=BusinessDocumentReviewInputSerializer,
    responses={200: BusinessDocumentReadSerializer},
)
class BusinessDocumentReviewView(APIView):
    permission_classes = (IsAuthenticated, IsAdmin)

    @transaction.atomic
    def post(self, request, document_id):
        document = get_object_or_404(
            BusinessDocument.objects.select_for_update(),
            document_id=document_id,
        )

        if document.review_status != BusinessDocument.ReviewStatus.PENDING:
            raise serializers.ValidationError(
                "Only documents pending review can be reviewed."
            )

        serializer = BusinessDocumentReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action = serializer.validated_data["action"]
        correction_reason = serializer.validated_data["correction_reason"]

        if action == BusinessDocumentReview.Action.APPROVE:
            document.review_status = BusinessDocument.ReviewStatus.APPROVED
        else:
            document.review_status = (
                BusinessDocument.ReviewStatus.CHANGES_REQUESTED
            )

        document.correction_reason = correction_reason
        document.reviewed_by = request.user
        document.reviewed_at = timezone.now()
        document.save(update_fields=[
            "review_status",
            "correction_reason",
            "reviewed_by",
            "reviewed_at",
            "updated_at",
        ])

        BusinessDocumentReview.objects.create(
            document=document,
            reviewed_by=request.user,
            action=action,
            correction_reason=correction_reason,
        )

        return Response(
            BusinessDocumentReadSerializer(document).data,
            status=status.HTTP_200_OK,
        )


@extend_schema(
    tags=["documents"],
    summary="Replace a business document",
    description=(
        "Replaces a document with a new file. Allowed when an administrator has "
        "requested corrections, or when the document is still unreviewed on a "
        "business that is still a draft (for example a wrong file was uploaded). "
        "The previous document is kept as SUPERSEDED and the replacement is "
        "submitted as PENDING. The business status is not changed. Use the "
        "can_replace flag on the document to decide whether to show the button."
    ),
    request=BusinessDocumentResubmissionSerializer,
    responses={201: BusinessDocumentReadSerializer},
)
class BusinessDocumentResubmissionView(APIView):
    permission_classes = (IsVendor,)
    parser_classes = (MultiPartParser, FormParser)

    @transaction.atomic
    def post(self, request, document_id):
        # The business is loaded in the same locked query, so a submission can't slip in half way through a replacement.
        previous_document = get_object_or_404(
            BusinessDocument.objects.select_related("business").select_for_update(),
            document_id=document_id,
            business__vendor=request.user,
        )

        if not previous_document.can_be_replaced:
            raise serializers.ValidationError(
                "This document can't be replaced. Only a document an "
                "administrator asked to be corrected, or an unreviewed one on "
                "a draft business, can be replaced."
            )

        serializer = BusinessDocumentResubmissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded_file = serializer.validated_data["file"]

        replacement = BusinessDocument.objects.create(
            business=previous_document.business,
            uploaded_by=request.user,
            document_type=previous_document.document_type,
            file=uploaded_file,
            original_filename=clean_filename(uploaded_file.name),
            version=previous_document.version + 1,
            previous_version=previous_document,
            review_status=BusinessDocument.ReviewStatus.PENDING,
        )

        previous_document.review_status = BusinessDocument.ReviewStatus.SUPERSEDED
        previous_document.save(update_fields=["review_status", "updated_at"])

        return Response(
            BusinessDocumentReadSerializer(replacement).data,
            status=status.HTTP_201_CREATED,
        )
