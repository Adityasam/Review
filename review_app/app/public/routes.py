from __future__ import annotations

import random
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..extensions import db
from ..models import Business, Category, ReviewSubmission, Tag
from ..utils.gemini import GeminiConfig, GeminiError, build_prompt, generate_review_text
from ..utils.validators import validate_language
from .forms import ReviewSubmitForm

public_bp = Blueprint("public", __name__)


@public_bp.get("/")
def home():
    return redirect(url_for("admin.settings"))


@public_bp.route("/r/<slug>", methods=["GET", "POST"])
def review_page(slug: str):
    stmt = (
        select(Business)
        .options(selectinload(Business.categories).selectinload(Category.tags))
        .filter_by(slug=slug)
    )
    business = db.session.execute(stmt).scalars().first()

    if not business:
        return render_template("errors/404.html"), 404

    form = ReviewSubmitForm()
    if request.method == "GET":
        # Only show non-internal categories to the user
        public_categories = [c for c in business.categories if not c.is_internal]
        return render_template("public/review.html", business=business, categories=public_categories, form=form)

    if not form.validate_on_submit():
        flash("Please select a language.", "danger")
        return redirect(url_for("public.review_page", slug=slug))

    try:
        language = validate_language(form.language.data)
    except Exception as e:
        flash(str(e), "danger")
        return redirect(url_for("public.review_page", slug=slug))

    # Only validate tags if the business actually has public tags to choose from
    public_tag_ids = {t.id for c in business.categories if not c.is_internal for t in c.tags}
    
    if public_tag_ids:
        selected_ids = request.form.getlist("tags")
        try:
            selected_ids_int = {int(x) for x in selected_ids}
        except Exception:
            selected_ids_int = set()

        if not selected_ids_int:
            flash("Please choose at least one tag.", "danger")
            return redirect(url_for("public.review_page", slug=slug))

        if not selected_ids_int.issubset(public_tag_ids):
            flash("Invalid tag selection. Please try again.", "danger")
            return redirect(url_for("public.review_page", slug=slug))
        
        tags = (
            db.session.execute(
                select(Tag)
                .filter(Tag.id.in_(selected_ids_int))
                .order_by(Tag.id.asc())
            )
            .scalars()
            .all()
        )
    else:
        tags = []

    tag_names = [t.name for t in tags]
    rating = 5

    # Select random internal categories, then one random tag from each
    internal_keywords = []
    internal_categories = [c for c in business.categories if c.is_internal and c.tags]
    if internal_categories:
        # Pick 1 to 3 random categories
        num_cats = min(len(internal_categories), random.randint(1, 3))
        selected_cats = random.sample(internal_categories, num_cats)
        for cat in selected_cats:
            internal_keywords.append(random.choice(cat.tags).name)

    cfg = GeminiConfig(
        api_key=current_app.config.get("GEMINI_API_KEY", ""),
        model=current_app.config.get("GEMINI_MODEL", "gemini-1.5-flash"),
    )

    prompt = build_prompt(
        business.slug,
        business.name,
        rating,
        tag_names,
        language,
        business_keywords=internal_keywords if internal_keywords else None,
        min_words=business.min_words,
        max_words=business.max_words,
    )
    try:
        review_text = generate_review_text(business.slug, cfg, prompt)
    except GeminiError as e:
        flash(str(e), "danger")
        return redirect(url_for("public.review_page", slug=slug))
    except Exception:
        flash("AI review generation failed. Please try again.", "danger")
        return redirect(url_for("public.review_page", slug=slug))

    submission = ReviewSubmission(
        business_id=business.id,
        rating=rating,
        language=language,
        generated_review=review_text,
    )
    submission.selected_tags = tags
    db.session.add(submission)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Could not save your review. Please try again.", "danger")
        return redirect(url_for("public.review_page", slug=slug))

    return render_template(
        "public/review_result.html",
        business=business,
        language=language,
        tags=tag_names,
        review_text=review_text,
    )
