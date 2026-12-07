"""Envelope encryption helpers (AES-256-GCM).

Dev: a static data key from settings. Prod: the data key is generated per tenant and wrapped by KMS
(``tenants.kms_key_ref``); only the wrapped key is stored. The interface stays the same.
"""
from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from te_core.config import get_settings

_MAGIC = b"TE1"


def _key() -> bytes:
    key = base64.b64decode(get_settings().data_key_b64.get_secret_value())
    if len(key) != 32:
        raise ValueError("data key must be 32 bytes (base64)")
    return key


def encrypt(plaintext: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return _MAGIC + nonce + AESGCM(_key()).encrypt(nonce, plaintext, aad)


def decrypt(blob: bytes, aad: bytes = b"") -> bytes:
    if not blob.startswith(_MAGIC):
        raise ValueError("not an encrypted blob")
    nonce, ct = blob[3:15], blob[15:]
    return AESGCM(_key()).decrypt(nonce, ct, aad)


def encrypt_str(value: str) -> str:
    return base64.b64encode(encrypt(value.encode())).decode()


def decrypt_str(value: str) -> str:
    return decrypt(base64.b64decode(value)).decode()
