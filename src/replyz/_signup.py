# Signup proof of work (hand-written). The rule is in the OpenAPI (getSignupChallenge): find a nonce of 1-32
# letters/digits such that SHA-256("<challenge>:<nonce>") starts with `difficulty` zero bits. At difficulty 20 that is
# about a million hashes (a few seconds in CPython). Nothing here is secret: the server checks the work.
from __future__ import annotations

import hashlib

_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def zero_bits(digest: bytes) -> int:
    """Leading zero bits of a digest."""
    bits = 0
    for byte in digest:
        if byte == 0:
            bits += 8
            continue
        return bits + (8 - byte.bit_length())
    return bits


def _base36(n: int) -> str:
    if n == 0:
        return "0"
    out = []
    while n:
        n, r = divmod(n, 36)
        out.append(_DIGITS[r])
    return "".join(reversed(out))


def solve_challenge(challenge: str, difficulty: int) -> str:
    """Finds a nonce for a challenge (base-36 counter, like the docs' example)."""
    prefix = f"{challenge}:".encode("utf-8")
    i = 0
    while True:
        nonce = _base36(i)
        if zero_bits(hashlib.sha256(prefix + nonce.encode("ascii")).digest()) >= difficulty:
            return nonce
        i += 1
