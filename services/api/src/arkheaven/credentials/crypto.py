"""Encrypts secrets with a one-off key, which is itself encrypted with the master key.

The master key lives in the server's settings, so a copy of the database is not enough
to read anything. The context (whose secret it is) must match to decrypt.
"""

import os
from base64 import b64decode

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from arkheaven.core.settings import settings

NONCE_SIZE = 12
MASTER_KEY = b64decode(settings.credentials_master_key.get_secret_value())
if len(MASTER_KEY) != 32:
    raise ValueError("CREDENTIALS_MASTER_KEY must be 32 random bytes in base64")


def encrypt(secret: str, context: str) -> tuple[bytes, bytes]:
    """Return the encrypted secret and the encrypted one-off key."""
    data_key = AESGCM.generate_key(256)
    return _seal(data_key, secret.encode(), context), _seal(MASTER_KEY, data_key, context)


def decrypt(ciphertext: bytes, wrapped_key: bytes, context: str) -> str:
    return _open(_open(MASTER_KEY, wrapped_key, context), ciphertext, context).decode()


def _seal(key: bytes, data: bytes, context: str) -> bytes:
    nonce = os.urandom(NONCE_SIZE)
    return nonce + AESGCM(key).encrypt(nonce, data, context.encode())


def _open(key: bytes, sealed: bytes, context: str) -> bytes:
    nonce, data = sealed[:NONCE_SIZE], sealed[NONCE_SIZE:]
    return AESGCM(key).decrypt(nonce, data, context.encode())
