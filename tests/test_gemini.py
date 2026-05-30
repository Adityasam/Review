from __future__ import annotations

import pytest

from review_app.app.utils.gemini import GeminiConfig, GeminiError, build_prompt, generate_review_text


def test_build_prompt_contains_key_fields():
    prompt = build_prompt("bright-slug", "Bright Dental", 5, ["Friendly staff", "Clean clinic"], "en", business_keywords=["modern", "affordable"], min_words=20, max_words=25)
    assert "Business: Bright Dental" in prompt
    assert "Friendly staff" in prompt
    assert "Context/Keywords: modern, affordable" in prompt
    # Since word count is random, we check if the label exists
    assert "Exactly" in prompt


def test_generate_review_text_requires_api_key():
    with pytest.raises(GeminiError):
        generate_review_text("slug", GeminiConfig(api_key="", model="gemini-1.5-flash"), "hi")
