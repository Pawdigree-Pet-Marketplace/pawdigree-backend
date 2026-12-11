from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _fernet():
    keys = settings.WALLET_ENCRYPTION_KEYS
    if not keys:
        raise ImproperlyConfigured("WALLET_ENCRYPTION_KEY is not set.")
    # The first key encrypts. Every listed key can decrypt, so a key can be
    # rotated by putting the new one first and keeping the old one after it.
    return MultiFernet([Fernet(key) for key in keys])


def encrypt(text):
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token):
    return _fernet().decrypt(token.encode()).decode()
