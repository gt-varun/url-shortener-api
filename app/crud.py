"""Data-access layer: short-code generation and URL persistence."""

import secrets
import string

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import URL

# Unambiguous alphabet: base62 is fine here since codes are copy/pasted, not typed.
ALPHABET = string.ascii_letters + string.digits

# Safety valve for the (very unlikely) case of repeated random collisions.
MAX_GENERATION_ATTEMPTS = 5


class ShortCodeTaken(Exception):
    """Raised when a caller-supplied custom code already exists."""


def generate_short_code(length: int) -> str:
    """Return a cryptographically random base62 code of the given length."""
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def get_by_short_code(db: Session, short_code: str) -> URL | None:
    """Look up a mapping by its short code."""
    return db.scalar(select(URL).where(URL.short_code == short_code))


def get_by_original_url(db: Session, original_url: str) -> URL | None:
    """Look up an existing mapping for a long URL, so we don't store duplicates."""
    return db.scalar(select(URL).where(URL.original_url == original_url))


def increment_visit_count(db: Session, short_code: str) -> None:
    """Atomically bump the visit counter for a short code."""
    db.execute(
        update(URL)
        .where(URL.short_code == short_code)
        .values(visit_count=URL.visit_count + 1)
    )
    db.commit()


def create_url(
    db: Session,
    original_url: str,
    code_length: int,
    custom_code: str | None = None,
) -> URL:
    """Create a short link for ``original_url``.

    A custom code is used as-is (and raises :class:`ShortCodeTaken` if it is
    already in use). Otherwise a random code is generated and retried on the
    rare chance of a unique-constraint collision.
    """
    if custom_code is not None:
        url = URL(short_code=custom_code, original_url=original_url)
        db.add(url)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise ShortCodeTaken(custom_code) from exc
        db.refresh(url)
        return url

    for _ in range(MAX_GENERATION_ATTEMPTS):
        url = URL(
            short_code=generate_short_code(code_length), original_url=original_url
        )
        db.add(url)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(url)
        return url

    raise RuntimeError("Could not generate a unique short code; try again.")
