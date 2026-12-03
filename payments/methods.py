from django.conf import settings

PAYMENT_METHODS = {
    "airtel_money": "Airtel Money",
    "mtn_momo": "MTN Mobile Money",
    "card": "Card",
}

# Shown under the methods list. Customers never see Pesapal as an option.
POWERED_BY = "Pesapal"


def is_available(code):
    """A method can take payments only once it is enabled in settings."""
    return code in settings.PAYMENT_AVAILABLE_METHODS


def list_methods():
    return [
        {"code": code, "label": label, "available": is_available(code)}
        for code, label in PAYMENT_METHODS.items()
    ]
