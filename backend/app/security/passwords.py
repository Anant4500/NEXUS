"""Password hashing, the password rules, and generated passwords.

Passwords are stored only as bcrypt hashes. bcrypt is deliberately slow and
salts every password, so a stolen database does not reveal them.
"""

from __future__ import annotations

import secrets

import bcrypt

from ..core.errors import ApiError

MIN_LENGTH = 10
# bcrypt reads at most 72 bytes; anything beyond would be silently ignored.
MAX_BYTES = 72

_COMMON = {
    "password", "passw0rd", "qwertyuiop", "1234567890", "0123456789",
    "letmein123", "welcome123", "admin12345", "iloveyou12", "changeme123",
    "password123", "password1234", "investigator", "nexus12345",
}

# For generated passwords: short, distinct words that are easy to read aloud
# and type. The strength comes from choosing three at random plus digits.
_WORDS = (
    "Amber Anchor Arrow Aspen Badge Banyan Basil Beacon Birch Bridge Cedar "
    "Chalk Cloud Cobalt Comet Copper Coral Cotton Crane Crystal Delta Dune "
    "Eagle Ember Falcon Fern Flint Forest Garnet Ginger Glacier Granite "
    "Harbor Hazel Heron Indigo Iris Island Ivory Jasmine Juniper Kite Lagoon "
    "Lantern Lemon Lotus Lunar Magnet Maple Marble Meadow Mango Mosaic Nectar "
    "Nimbus Oasis Olive Onyx Orbit Orchid Otter Pebble Pepper Pine Planet "
    "Prism Quartz Raven Ridge River Robin Saffron Sage Sierra Silver Solar "
    "Sparrow Spruce Stone Summit Sunset Teak Temple Thunder Tiger Topaz "
    "Tulip Tundra Valley Velvet Violet Walnut Willow Winter Zenith Zephyr"
).split()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


# Compared against when there is no account, so that a wrong email takes as
# long to answer as a wrong password and the two cannot be told apart.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def verify_password(password: str, password_hash: str | None) -> bool:
    raw = password.encode("utf-8")
    usable = len(raw) <= MAX_BYTES
    matches = bcrypt.checkpw(raw if usable else b"x",
                             (password_hash or _DUMMY_HASH).encode("ascii"))
    return matches and usable and password_hash is not None


def check_new_password(password: str, email: str = "") -> None:
    """Raise a 422 with a clear reason when a password is not acceptable."""
    reason = None
    if len(password) < MIN_LENGTH:
        reason = f"Use at least {MIN_LENGTH} characters."
    elif len(password.encode("utf-8")) > MAX_BYTES:
        reason = f"Use at most {MAX_BYTES} characters."
    elif password.lower() in _COMMON or len(set(password)) < 4:
        reason = "This password is too easy to guess. Choose another one."
    elif email and email.split("@")[0].lower() == password.lower():
        reason = "The password must not be the same as the email address."
    if reason:
        raise ApiError("WEAK_PASSWORD", reason, 422)


def generate_password() -> str:
    """A random password a person can type, e.g. Word-Word-Word-1234."""
    words = [secrets.choice(_WORDS) for _ in range(3)]
    return "-".join([*words, f"{secrets.randbelow(10_000):04d}"])
