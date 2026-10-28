"""Keys derived from DOCSHIELD_SECRET.

Each use gets its own key (HKDF-SHA256 with a distinct label), so a key used for
signing can never be reused for encryption. Without DOCSHIELD_SECRET a random
per-process secret is used: tokens then stop working after a restart.
"""
from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import config

_MASTER = (config.SECRET or base64.urlsafe_b64encode(os.urandom(32)).decode()).encode()


def derive(label: str, length: int = 32) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=b"docshield-sa/v1",
                info=label.encode()).derive(_MASTER)


def fernet_key(label: str) -> bytes:
    return base64.urlsafe_b64encode(derive(label))
