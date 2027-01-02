"""Small help with the words of an answer."""

from __future__ import annotations


def many(n: int, one: str, more: str = "") -> str:
    """many(1, "file") -> "1 file", many(1200, "file") -> "1,200 files\""""
    return f"{n:,} {one if n == 1 else more or one + 's'}"
