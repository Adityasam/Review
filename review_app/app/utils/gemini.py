from __future__ import annotations

from dataclasses import dataclass
import os
import json

import random

review_file = "review_record.json"

class GeminiError(RuntimeError):
    pass


@dataclass(frozen=True)
class GeminiConfig:
    api_key: str
    model: str


def build_prompt(
    business_slug: str,
    business_name: str,
    rating: int,
    tags: list[str],
    language: str,
    business_keywords: list[str] | None = None,
    min_words: int = 30,
    max_words: int = 40,
) -> str:
    language_hint = {
        "en": {"lang": "English", "script": "Latin"},
        "hi": {"lang": "Hindi", "script": "Devanagari"},
        "hinglish": {"lang": "Hinglish", "script": "Latin"},
    }[language]

    review_record = {}
    if os.path.exists(review_file):
        with open(review_file, "r") as f:
            review_record = json.load(f)

    reviews = []
    if business_slug in review_record:
        reviews = review_record[business_slug]

    tags_line = ", ".join(tags)
    prompt = (
        "You are writing a short customer review.\n"
        f"Business: {business_name}\n"
        f"Highlights (tags): {tags_line}\n"
    )

    if len(reviews) > 0:
        prompt += f"Make the review totally unique from previous reviews: {', '.join(reviews)}\n"

    if business_keywords:
        prompt += f"Context/Keywords: {', '.join(business_keywords)}\n"

    # Use business specific word count range
    review_len = random.randint(min_words, max_words)

    print(f"Language hint: {language_hint['lang']}")
    prompt += (
        f"Language should strictly be: {language_hint['lang']}\n"
        f"Script should strictly be: {language_hint['script']}\n"
        "Constraints:\n"
        f"- Exactly {review_len} words\n"
        "- Natural, coherent, and aligned to the rating\n"
        "- No emojis\n"
        "- One paragraph, no line breaks\n"
        "- Make it sound natural and human-like conversational with casual grammar and tone\n"
        "- Do not use the business name in the start of the review\n"
        "Return only the review text."
    )
    return prompt


def generate_review_text(business_slug: str, cfg: GeminiConfig, prompt: str) -> str:
    if not cfg.api_key:
        raise GeminiError("Gemini is not configured. Set GEMINI_API_KEY.")
    try:
        import google.generativeai as genai
    except Exception as e:
        raise GeminiError("Gemini dependency is missing.") from e

    try:
        genai.configure(api_key=cfg.api_key)
        model = genai.GenerativeModel(cfg.model)
        resp = model.generate_content(
            prompt,
            generation_config={
                "temperature": 0.7,
                "max_output_tokens": 120,
                "candidate_count": 1,
            },
        )
        text = (getattr(resp, "text", None) or "").strip()
    except Exception as e:
        raise GeminiError("Gemini request failed.") from e

    if not text:
        raise GeminiError("Gemini returned an empty response.")

    final_resp = " ".join(text.split())

    review_record = {}
    if os.path.exists(review_file):
        with open(review_file, "r") as f:
            review_record = json.load(f)
            if business_slug not in review_record:
                review_record[business_slug] = []
            review_record[business_slug].append(final_resp)
            if review_record[business_slug]:
                review_record[business_slug] = review_record[business_slug][-5:]
    
    with open(review_file, "w") as f:
        json.dump(review_record, f, indent=2)

    return final_resp
