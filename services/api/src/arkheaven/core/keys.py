import hmac

from arkheaven.core.settings import settings


def derive_key(purpose: str) -> bytes:
    """A separate key for each purpose, all made from the one master key in our settings."""
    master = settings.credentials_master_key.get_secret_value().encode()
    return hmac.digest(master, purpose.encode(), "sha256")
