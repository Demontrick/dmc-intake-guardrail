import base64
import json
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv

load_dotenv()


def _get_aesgcm() -> AESGCM:
    raw_key = os.environ.get("INTAKE_MASTER_KEY", "").strip()
    if not raw_key:
        raise RuntimeError("INTAKE_MASTER_KEY is not set")
    key_bytes = base64.urlsafe_b64decode(raw_key.encode("utf-8"))
    if len(key_bytes) != 32:
        raise RuntimeError("INTAKE_MASTER_KEY must decode to 32 bytes")
    return AESGCM(key_bytes)


def mint_token() -> str:
    return f"PII_{secrets.token_hex(4)}"


def seal_pii_map(pii_map: dict[str, str]) -> str:
    if not pii_map:
        return ""
    aes = _get_aesgcm()
    nonce = os.urandom(12)
    plaintext = json.dumps(pii_map, ensure_ascii=False).encode("utf-8")
    ciphertext = aes.encrypt(nonce, plaintext, None)
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("utf-8")


def unseal_pii_map(sealed_blob: str) -> dict[str, str]:
    if not sealed_blob:
        return {}
    aes = _get_aesgcm()
    raw = base64.urlsafe_b64decode(sealed_blob.encode("utf-8"))
    nonce, ciphertext = raw[:12], raw[12:]
    plaintext = aes.decrypt(nonce, ciphertext, None)
    return json.loads(plaintext.decode("utf-8"))