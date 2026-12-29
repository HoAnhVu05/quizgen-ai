# -*- coding: utf-8 -*-
"""Pure-stdlib authenticated symmetric encryption (HMAC-SHA256 CTR + Encrypt-then-MAC)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from typing import Tuple

_VERSION_PREFIX = "v1:"
_NONCE_LEN = 16
_TAG_LEN = 32
_ENC_KEY_CONTEXT = b"quizgen:moodle_token:enc:v1"
_MAC_KEY_CONTEXT = b"quizgen:moodle_token:mac:v1"
_DEV_FALLBACK_KEY = "quizgen-super-secret-academic-key-2026"


def _resolve_master_key() -> bytes:
    raw = (os.getenv("MOODLE_TOKEN_ENCRYPTION_KEY") or os.getenv("SECRET_KEY") or "").strip()
    if raw:
        return raw.encode("utf-8")
    env = os.getenv("ENVIRONMENT", "").strip().lower()
    if env == "production":
        raise RuntimeError("SECRET_KEY or MOODLE_TOKEN_ENCRYPTION_KEY must be set in production.")
    return _DEV_FALLBACK_KEY.encode("utf-8")


def _derive_subkeys() -> Tuple[bytes, bytes]:
    master = _resolve_master_key()
    enc_key = hmac.new(master, _ENC_KEY_CONTEXT, hashlib.sha256).digest()
    mac_key = hmac.new(master, _MAC_KEY_CONTEXT, hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_keystream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    if not data:
        return b""
    out = bytearray(len(data))
    offset = 0
    counter = 0
    while offset < len(data):
        block = hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        chunk_len = min(len(block), len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


def _compute_tag(mac_key: bytes, aad_bytes: bytes, nonce: bytes, ciphertext: bytes) -> bytes:
    msg = b"v1|" + aad_bytes + b"|" + nonce + ciphertext
    return hmac.new(mac_key, msg, hashlib.sha256).digest()


def encrypt_secret_value(plaintext: str, aad: str) -> str:
    """Encrypt a secret string bound to associated data (e.g., canonical user_id)."""
    if not isinstance(plaintext, str) or not plaintext:
        raise ValueError("Secret value to encrypt must be a non-empty string.")
    enc_key, mac_key = _derive_subkeys()
    nonce = secrets.token_bytes(_NONCE_LEN)
    aad_bytes = str(aad or "").encode("utf-8")
    ciphertext = _xor_keystream(plaintext.encode("utf-8"), enc_key, nonce)
    tag = _compute_tag(mac_key, aad_bytes, nonce, ciphertext)
    blob = base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")
    return f"{_VERSION_PREFIX}{blob}"


def decrypt_secret_value(token: str, aad: str) -> str:
    """Verify Encrypt-then-MAC tag against AAD and decrypt a v1 encrypted secret."""
    if not isinstance(token, str) or not token.startswith(_VERSION_PREFIX):
        raise ValueError("Unsupported encrypted token format.")
    raw_b64 = token[len(_VERSION_PREFIX):]
    try:
        packed = base64.urlsafe_b64decode(raw_b64.encode("ascii"))
    except Exception as exc:
        raise ValueError("Invalid encrypted token encoding.") from exc
    if len(packed) < _NONCE_LEN + _TAG_LEN + 1:
        raise ValueError("Encrypted token payload is truncated.")
    nonce = packed[:_NONCE_LEN]
    tag = packed[_NONCE_LEN:_NONCE_LEN + _TAG_LEN]
    ciphertext = packed[_NONCE_LEN + _TAG_LEN:]
    enc_key, mac_key = _derive_subkeys()
    aad_bytes = str(aad or "").encode("utf-8")
    expected_tag = _compute_tag(mac_key, aad_bytes, nonce, ciphertext)
    if not hmac.compare_digest(expected_tag, tag):
        raise ValueError("Encrypted token authentication failed.")
    plaintext_bytes = _xor_keystream(ciphertext, enc_key, nonce)
    try:
        return plaintext_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Decrypted token is not valid UTF-8.") from exc
