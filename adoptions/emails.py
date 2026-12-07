import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_adoption_application_approved_email(application):
    """Email the customer after their adoption request is approved."""
    try:
        context = {
            "customer_name": (
                application.customer.first_name
                or application.customer.username
                or "there"
            ),
            "pet_name": application.pet.name,
            "request_url": (
                f"{settings.FRONTEND_URL.rstrip('/')}/customer/adoption"
                f"?view=requests&request={application.application_id}"
            ),
        }
        text_content = render_to_string(
            "adoptions/emails/application_approved.txt", context
        )
        html_content = render_to_string(
            "adoptions/emails/application_approved.html", context
        )

        message = EmailMultiAlternatives(
            subject="Your adoption request has been approved",
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[application.customer.email],
        )
        message.attach_alternative(html_content, "text/html")
        message.send(fail_silently=False)
    except Exception:
        logger.exception(
            "Could not send approval email for adoption application %s",
            application.application_id,
        )
        return False

    return True