from __future__ import annotations

from review_app.app.utils.slug import slugify_base, unique_slug


def test_slugify_base_basic():
    assert slugify_base("Bright Dental Clinic") == "bright-dental-clinic"


def test_slugify_base_fallback():
    assert slugify_base("!!!") == "business"


def test_unique_slug_adds_suffix():
    existing = {"bright-dental-clinic", "bright-dental-clinic-2"}
    assert unique_slug("bright-dental-clinic", existing) == "bright-dental-clinic-3"
