"""
Signed messages between services (webhooks). The sender signs the time and the body with a secret both sides know. The
receiver can then tell that the message is genuine, unchanged and recent, so a copied one cannot be sent again later.
"""
import hashlib
import hmac
import time

MAX_AGE_SECONDS = 300


def sign(secret: str, body: bytes, timestamp: str) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def headers(secret: str, body: bytes) -> dict[str, str]:
    timestamp = str(int(time.time()))
    return {"X-Timestamp": timestamp, "X-Signature": sign(secret, body, timestamp)}


def is_genuine(secret: str, body: bytes, timestamp: str, signature: str) -> bool:
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > MAX_AGE_SECONDS:
        return False
    return hmac.compare_digest(sign(secret, body, timestamp).encode(), signature.encode())
