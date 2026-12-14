import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_pet_listing_approved_email(pet):
    """Email the vendor after their pet listing is approved."""
    context = {
        "vendor": pet.vendor,
        "pet_name": pet.name,
        "dashboard_url": f"{settings.FRONTEND_URL.rstrip('/')}/vendor/dashboard",
    }

    try:
        text_body = render_to_string(
            "pets/emails/listing_approved.txt", context
        )
        html_body = render_to_string(
            "pets/emails/listing_approved.html", context
        )

        message = EmailMultiAlternatives(
            subject="Your pet listing is approved!",
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[pet.vendor.email],
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception:
        logger.exception(
            "Could not send listing approval email for pet %s", pet.pk
        )
        return False

    return True
