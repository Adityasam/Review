from __future__ import annotations

import os

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import select

from ..extensions import db
from ..models import Business, Category, Tag
from ..utils.qr import generate_qr_png
from ..utils.slug import slugify_base, unique_slug
from ..utils.validators import is_valid_google_business_url, validate_business_name
from .forms import BusinessCreateForm

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _validate_short_name(value: str, *, field: str, min_len: int = 2, max_len: int = 80) -> str:
    if value is None:
        raise ValueError(f"{field} is required.")
    cleaned = " ".join(str(value).split()).strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{field} is too short.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field} is too long.")
    return cleaned


@admin_bp.get("/settings")
def settings():
    businesses = db.session.execute(select(Business).order_by(Business.id.desc())).scalars().all()
    form = BusinessCreateForm()
    return render_template("admin/settings.html", businesses=businesses, form=form)


def _get_review_url(business_slug: str) -> str:
    base_url = current_app.config.get("BASE_URL")
    if base_url:
        return f"{base_url}/r/{business_slug}"
    return url_for("public.review_page", slug=business_slug, _external=True)


@admin_bp.post("/businesses")
def create_business():
    form = BusinessCreateForm()
    if not form.validate_on_submit():
        flash("Please fix the highlighted fields.", "danger")
        return redirect(url_for("admin.settings"))

    try:
        name = validate_business_name(form.name.data)
    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("admin.settings"))

    business_type_raw = (form.business_type.data or "").strip()
    if business_type_raw:
        try:
            business_type = _validate_short_name(
                business_type_raw,
                field="Business type",
                min_len=2,
                max_len=60,
            )
        except ValueError as e:
            flash(str(e), "danger")
            return redirect(url_for("admin.settings"))
    else:
        business_type = None

    google_url = (form.google_url.data or "").strip()
    if google_url and not is_valid_google_business_url(google_url):
        flash("Please enter a valid Google Business Profile / Maps URL.", "danger")
        return redirect(url_for("admin.settings"))

    existing = set(db.session.execute(select(Business.slug)).scalars().all())
    base_slug = slugify_base(name)
    slug = unique_slug(base_slug, existing)

    business = Business(
        name=name,
        business_type=business_type,
        slug=slug,
        google_url=google_url or None,
        min_words=form.min_words.data,
        max_words=form.max_words.data,
    )
    db.session.add(business)

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Could not save business. Please try a different name.", "danger")
        return redirect(url_for("admin.settings"))

    try:
        review_url = _get_review_url(business.slug)
        qr_filename = generate_qr_png(current_app.static_folder, f"{business.slug}.png", review_url)
        business.qr_filename = qr_filename
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Business created, but QR generation failed. You can retry by editing later.", "warning")

    flash("Business created successfully.", "success")
    return redirect(url_for("admin.settings"))


@admin_bp.put("/businesses/<int:business_id>")
def update_business(business_id: int):
    data = request.get_json(silent=True) or {}

    business = db.session.get(Business, business_id)
    if not business:
        return jsonify({"ok": False, "error": "Business not found."}), 404

    try:
        name = validate_business_name(data.get("name", ""))
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    business_type_raw = (data.get("business_type") or "").strip()
    if business_type_raw:
        try:
            business_type = _validate_short_name(
                business_type_raw,
                field="Business type",
                min_len=2,
                max_len=60,
            )
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
    else:
        business_type = None

    google_url = (data.get("google_url") or "").strip()
    if google_url and not is_valid_google_business_url(google_url):
        return jsonify({"ok": False, "error": "Please enter a valid Google Business Profile / Maps URL."}), 400

    business.name = name
    business.business_type = business_type
    business.google_url = google_url or None
    business.min_words = data.get("min_words", 30)
    business.max_words = data.get("max_words", 40)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Could not save changes."}), 400

    # Always regenerate QR code on update to ensure it uses the latest BASE_URL
    try:
        review_url = _get_review_url(business.slug)
        qr_filename = generate_qr_png(current_app.static_folder, f"{business.slug}.png", review_url)
        business.qr_filename = qr_filename
        db.session.commit()
    except Exception:
        db.session.rollback()
        # Non-critical failure for the update response
        pass

    return jsonify(
        {
            "ok": True,
            "business": {
                "id": business.id,
                "name": business.name,
                "business_type": business.business_type,
                "google_url": business.google_url,
                "slug": business.slug,
            },
        }
    )


@admin_bp.delete("/businesses/<int:business_id>")
def delete_business(business_id: int):
    business = db.session.get(Business, business_id)
    if not business:
        return jsonify({"ok": False, "error": "Business not found."}), 404

    qr_filename = business.qr_filename
    db.session.delete(business)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Could not delete business."}), 400

    if qr_filename:
        try:
            qr_path = os.path.join(current_app.static_folder, "qrcodes", os.path.basename(qr_filename))
            if os.path.exists(qr_path):
                os.remove(qr_path)
        except Exception:
            pass

    return jsonify({"ok": True})


@admin_bp.post("/businesses/<int:business_id>/categories")
def create_category(business_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = _validate_short_name(data.get("name"), field="Category name", max_len=80)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    business = db.session.get(Business, business_id)
    if not business:
        return jsonify({"ok": False, "error": "Business not found."}), 404

    is_internal = bool(data.get("is_internal", False))
    category = Category(business_id=business.id, name=name, is_internal=is_internal)
    db.session.add(category)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Category already exists."}), 400

    return jsonify({"ok": True, "category": {"id": category.id, "name": category.name, "is_internal": category.is_internal}})


@admin_bp.put("/categories/<int:category_id>")
def rename_category(category_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = _validate_short_name(data.get("name"), field="Category name", max_len=80)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    category = db.session.get(Category, category_id)
    if not category:
        return jsonify({"ok": False, "error": "Category not found."}), 404

    category.name = name
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Could not rename category."}), 400

    return jsonify({"ok": True})


@admin_bp.delete("/categories/<int:category_id>")
def delete_category(category_id: int):
    category = db.session.get(Category, category_id)
    if not category:
        return jsonify({"ok": False, "error": "Category not found."}), 404
    db.session.delete(category)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Could not delete category."}), 400
    return jsonify({"ok": True})


@admin_bp.post("/categories/<int:category_id>/tags")
def create_tag(category_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = _validate_short_name(data.get("name"), field="Tag name", min_len=1, max_len=60)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    category = db.session.get(Category, category_id)
    if not category:
        return jsonify({"ok": False, "error": "Category not found."}), 404

    tag = Tag(category_id=category.id, name=name)
    db.session.add(tag)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Tag already exists."}), 400

    return jsonify({"ok": True, "tag": {"id": tag.id, "name": tag.name, "category_id": tag.category_id}})


@admin_bp.put("/tags/<int:tag_id>")
def rename_tag(tag_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = _validate_short_name(data.get("name"), field="Tag name", min_len=1, max_len=60)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    tag = db.session.get(Tag, tag_id)
    if not tag:
        return jsonify({"ok": False, "error": "Tag not found."}), 404

    tag.name = name
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Could not rename tag."}), 400

    return jsonify({"ok": True})


@admin_bp.delete("/tags/<int:tag_id>")
def delete_tag(tag_id: int):
    tag = db.session.get(Tag, tag_id)
    if not tag:
        return jsonify({"ok": False, "error": "Tag not found."}), 404
    db.session.delete(tag)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Could not delete tag."}), 400
    return jsonify({"ok": True})
