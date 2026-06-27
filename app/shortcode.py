"""
shortcode.py
------------
Short-code generation strategy.

Approach: base62-encode a random integer drawn from a large keyspace, with
a collision check + retry at the DB layer (see crud.py). This is simpler
than a counter/Snowflake-ID approach and avoids a single global counter
becoming a write bottleneck or a coordination point in a multi-instance
deployment -- a deliberate trade-off, documented in docs/ARCHITECTURE.md.
"""
import secrets
import string

_ALPHABET = string.ascii_letters + string.digits  # 62 chars
DEFAULT_LENGTH = 7  # 62^7 ≈ 3.5 trillion codes -> collision risk negligible


def generate_code(length: int = DEFAULT_LENGTH) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))
