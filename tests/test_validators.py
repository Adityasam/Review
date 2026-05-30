from __future__ import annotations

import pytest

from review_app.app.utils.validators import (
    is_valid_google_business_url,
    validate_business_name,
    validate_language,
    validate_rating,
)


def test_validate_business_name_trims_and_normalizes():
    assert validate_business_name("  Bright   Dental  ") == "Bright Dental"


def test_validate_business_name_rejects_short():
    with pytest.raises(ValueError):
        validate_business_name("A")


def test_google_url_accepts_maps_place():
    assert is_valid_google_business_url("https://www.google.com/maps/place/Some+Place") is True


def test_google_url_accepts_short():
    assert is_valid_google_business_url("https://maps.app.goo.gl/abcd") is True


def test_google_url_rejects_non_google():
    assert is_valid_google_business_url("https://example.com/maps/place/x") is False


def test_rating_validation():
    assert validate_rating(5) == 5
    with pytest.raises(ValueError):
        validate_rating(0)


def test_language_validation():
    assert validate_language("hi") == "hi"
    with pytest.raises(ValueError):
        validate_language("fr")
