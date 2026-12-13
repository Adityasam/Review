from __future__ import annotations

import json
import os
import random
import re
import time
import unicodedata
from datetime import datetime, timedelta
from urllib.parse import urlparse

import qrcode
from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect, FlaskForm
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from wtforms import HiddenField, IntegerField, SelectField, StringField
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash
from wtforms.validators import URL, DataRequired, Length, NumberRange, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
load_dotenv()

app = Flask(__name__, instance_relative_config=True)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", "dev-secret-key-change-me"),
    SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///review_app.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    WTF_CSRF_TIME_LIMIT=None,
    GEMINI_API_KEY=os.getenv("GEMINI_API_KEY", ""),
    GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
    BASE_URL=os.getenv("BASE_URL", "").rstrip("/"),  # used for QR code links
    ADMIN_USERNAME=os.getenv("ADMIN_USERNAME", ""),
    ADMIN_PASSWORD_HASH=os.getenv("ADMIN_PASSWORD_HASH", ""),
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("BASE_URL", "").startswith("https://"),
)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # behind nginx: real client IP for the login limiter
os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)
csrf = CSRFProtect(app)

REVIEW_FILE = os.path.join(BASE_DIR, "review_record.json")


# ---------------------------------------------------------------- models

review_tag = db.Table(
    "review_tag",
    db.Column("review_id", db.Integer, db.ForeignKey("review_submission.id"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tag.id"), primary_key=True),
)


class Business(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    business_type = db.Column(db.String(60), nullable=True)
    slug = db.Column(db.String(140), nullable=False, unique=True, index=True)
    google_url = db.Column(db.String(500), nullable=True)
    qr_filename = db.Column(db.String(255), nullable=True)
    min_words = db.Column(db.Integer, nullable=False, default=30)
    max_words = db.Column(db.Integer, nullable=False, default=40)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    categories = db.relationship("Category", back_populates="business", cascade="all, delete-orphan", order_by="Category.id")
    reviews = db.relationship(
        "ReviewSubmission", back_populates="business", cascade="all, delete-orphan", order_by="ReviewSubmission.id.desc()"
    )


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    is_internal = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    business = db.relationship("Business", back_populates="categories")
    tags = db.relationship("Tag", back_populates="category", cascade="all, delete-orphan", order_by="Tag.id")

    __table_args__ = (db.UniqueConstraint("business_id", "name", name="uq_category_business_name"),)


class Tag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False, index=True)
    name = db.Column(db.String(60), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    category = db.relationship("Category", back_populates="tags")

    __table_args__ = (db.UniqueConstraint("category_id", "name", name="uq_tag_category_name"),)


class ReviewSubmission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False)
    language = db.Column(db.String(12), nullable=False, default="en")
    selected_tags = db.relationship("Tag", secondary=review_tag, lazy="subquery")
    generated_review = db.Column(db.String(600), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    business = db.relationship("Business", back_populates="reviews")


# ponytail: create_all replaces Flask-Migrate; bring migrations back if the schema starts changing on live DBs
with app.app_context():
    db.create_all()


# ---------------------------------------------------------------- forms

class BusinessCreateForm(FlaskForm):
    name = StringField("Business name", validators=[DataRequired(), Length(min=2, max=120)])
    business_type = StringField("Business type", validators=[Optional(), Length(min=2, max=60)])
    google_url = StringField("Google Business Profile URL", validators=[Optional(), Length(max=500), URL()])
    min_words = IntegerField("Min Words", default=30, validators=[DataRequired(), NumberRange(min=5, max=200)])
    max_words = IntegerField("Max Words", default=40, validators=[DataRequired(), NumberRange(min=5, max=200)])


class ReviewSubmitForm(FlaskForm):
    rating = HiddenField(default="5")
    language = SelectField(
        "Language",
        choices=[("en", "English"), ("hi", "Hindi"), ("hinglish", "Hinglish")],
        validators=[DataRequired()],
    )


# ---------------------------------------------------------------- helpers

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_MAPS_HINT_RE = re.compile(r"(?:/maps|/place|/search|/local|/review|/writeareview|/biz/)", re.IGNORECASE)
_GOOGLE_HOSTS = ("google.com", "google.co.in", "google.co.uk", "google.ca", "goo.gl")
LANGUAGES = {
    "en": {"lang": "English", "script": "Latin"},
    "hi": {"lang": "Hindi", "script": "Devanagari"},
    "hinglish": {"lang": "Hinglish", "script": "Latin"},
}


class GeminiError(RuntimeError):
    pass


def clean_name(value, *, field: str, min_len: int = 2, max_len: int = 80) -> str:
    if value is None:
        raise ValueError(f"{field} is required.")
    cleaned = " ".join(str(value).split())
    if len(cleaned) < min_len:
        raise ValueError(f"{field} is too short.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field} is too long.")
    return cleaned


def is_valid_google_business_url(url: str) -> bool:
    if not url:
        return True
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host.endswith(_GOOGLE_HOSTS):
        return False
    if host.endswith("goo.gl"):
        return True
    path = parsed.path or ""
    return bool(_MAPS_HINT_RE.search(path) or "maps" in (parsed.netloc + path))


def unique_slug(value: str) -> str:
    base = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    base = _NON_ALNUM_RE.sub("-", base.lower().strip()).strip("-") or "business"
    existing = set(db.session.execute(select(Business.slug)).scalars())
    slug, i = base, 2
    while slug in existing:
        slug, i = f"{base}-{i}", i + 1
    return slug


def generate_qr(business: Business) -> None:
    base_url = app.config["BASE_URL"]
    url = f"{base_url}/r/{business.slug}" if base_url else url_for("review_page", slug=business.slug, _external=True)
    qr_dir = os.path.join(app.static_folder, "qrcodes")
    os.makedirs(qr_dir, exist_ok=True)
    filename = f"{business.slug}.png"
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(url)
    qr.make(fit=True)
    qr.make_image(fill_color="black", back_color="white").save(os.path.join(qr_dir, filename))
    business.qr_filename = filename


def load_review_record() -> dict:
    if os.path.exists(REVIEW_FILE):
        with open(REVIEW_FILE) as f:
            return json.load(f)
    return {}


def build_prompt(slug, business_name, tags, language, keywords=None, min_words=30, max_words=40) -> str:
    hint = LANGUAGES[language]
    previous = load_review_record().get(slug, [])
    prompt = f"You are writing a short customer review.\nBusiness: {business_name}\nHighlights (tags): {', '.join(tags)}\n"
    if previous:
        prompt += f"Make the review totally unique from previous reviews: {', '.join(previous)}\n"
    if keywords:
        prompt += f"Context/Keywords: {', '.join(keywords)}\n"
    return prompt + (
        f"Language should strictly be: {hint['lang']}\n"
        f"Script should strictly be: {hint['script']}\n"
        "Constraints:\n"
        f"- Exactly {random.randint(min_words, max_words)} words\n"
        "- Natural, coherent, and aligned to the rating\n"
        "- No emojis\n"
        "- One paragraph, no line breaks\n"
        "- Make it sound natural and human-like conversational with casual grammar and tone\n"
        "- Do not use the business name in the start of the review\n"
        "Return only the review text."
    )


def generate_review_text(slug: str, prompt: str) -> str:
    api_key = app.config["GEMINI_API_KEY"]
    if not api_key:
        raise GeminiError("Gemini is not configured. Set GEMINI_API_KEY.")
    try:
        import google.generativeai as genai
    except Exception as e:
        raise GeminiError("Gemini dependency is missing.") from e
    try:
        genai.configure(api_key=api_key)
        resp = genai.GenerativeModel(app.config["GEMINI_MODEL"]).generate_content(
            prompt,
            generation_config={"temperature": 1.5, "max_output_tokens": 1024, "candidate_count": 1, "top_p": 0.95, "top_k": 40},
        )
        text = " ".join((getattr(resp, "text", None) or "").split())
    except Exception as e:
        raise GeminiError("Gemini request failed.") from e
    if not text:
        raise GeminiError("Gemini returned an empty response.")

    # keep last 5 reviews per business so the next prompt can avoid repeats
    record = load_review_record()
    record[slug] = (record.get(slug, []) + [text])[-5:]
    with open(REVIEW_FILE, "w") as f:
        json.dump(record, f, indent=2)
    return text


def commit_or_error(message: str):
    """Commit; on failure roll back and return a JSON 400 response, else None."""
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"ok": False, "error": message}), 400
    return None


def not_found(what: str):
    return jsonify({"ok": False, "error": f"{what} not found."}), 404


# ---------------------------------------------------------------- admin login

LOGIN_WINDOW, LOGIN_MAX_FAILS = 15 * 60, 5
_login_fails: dict[str, list[float]] = {}  # ip -> failure times (per worker process)


@app.before_request
def require_admin():
    if not request.path.startswith("/admin") or session.get("admin"):
        return None
    if request.method == "GET":
        return redirect(url_for("login", next=request.full_path.rstrip("?")))
    return jsonify({"ok": False, "error": "Session expired. Please log in again."}), 401


@app.route("/login", methods=["GET", "POST"])
def login():
    nxt = request.values.get("next", "")
    if not nxt.startswith("/") or nxt.startswith("//"):
        nxt = url_for("settings")
    if session.get("admin"):
        return redirect(nxt)
    error = None
    if request.method == "POST":
        ip = request.remote_addr or "?"
        now = time.time()
        fails = [t for t in _login_fails.get(ip, []) if now - t < LOGIN_WINDOW]
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if len(fails) >= LOGIN_MAX_FAILS:
            error = "Too many attempts. Try again in 15 minutes."
        elif (app.config["ADMIN_PASSWORD_HASH"] and username.lower() == app.config["ADMIN_USERNAME"].lower()
              and check_password_hash(app.config["ADMIN_PASSWORD_HASH"], password)):
            _login_fails.pop(ip, None)
            session.clear()
            session["admin"] = app.config["ADMIN_USERNAME"]
            session.permanent = True
            return redirect(nxt)
        else:
            fails.append(now)
            error = "Wrong username or password."
        _login_fails[ip] = fails
    return render_template("admin/login.html", error=error, next=nxt), 401 if error else 200


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- admin routes

@app.get("/")
def home():
    return redirect(url_for("settings"))


@app.get("/admin/settings")
def settings():
    businesses = db.session.execute(select(Business).order_by(Business.id.desc())).scalars().all()
    # Redraw QR images that are missing on disk (e.g. static/ was replaced by a redeploy)
    qr_dir = os.path.join(app.static_folder, "qrcodes")
    redrawn = False
    for b in businesses:
        if not b.qr_filename or not os.path.exists(os.path.join(qr_dir, os.path.basename(b.qr_filename))):
            try:
                generate_qr(b)
                redrawn = True
            except Exception:
                app.logger.exception("QR redraw failed for %s", b.slug)
    if redrawn:
        db.session.commit()
    return render_template("admin/settings.html", businesses=businesses, form=BusinessCreateForm())


@app.post("/admin/businesses")
def create_business():
    form = BusinessCreateForm()
    if not form.validate_on_submit():
        flash("Please fix the highlighted fields.", "danger")
        return redirect(url_for("settings"))
    try:
        name = clean_name(form.name.data, field="Business name", max_len=120)
        business_type = (form.business_type.data or "").strip()
        business_type = clean_name(business_type, field="Business type", max_len=60) if business_type else None
    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("settings"))

    google_url = (form.google_url.data or "").strip()
    if not is_valid_google_business_url(google_url):
        flash("Please enter a valid Google Business Profile / Maps URL.", "danger")
        return redirect(url_for("settings"))

    business = Business(
        name=name,
        business_type=business_type,
        slug=unique_slug(name),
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
        return redirect(url_for("settings"))

    try:
        generate_qr(business)
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Business created, but QR generation failed. You can retry by editing later.", "warning")

    flash("Business created successfully.", "success")
    return redirect(url_for("settings"))


@app.put("/admin/businesses/<int:business_id>")
def update_business(business_id: int):
    data = request.get_json(silent=True) or {}
    business = db.session.get(Business, business_id)
    if not business:
        return not_found("Business")
    try:
        name = clean_name(data.get("name", ""), field="Business name", max_len=120)
        business_type = (data.get("business_type") or "").strip()
        business_type = clean_name(business_type, field="Business type", max_len=60) if business_type else None
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    google_url = (data.get("google_url") or "").strip()
    if not is_valid_google_business_url(google_url):
        return jsonify({"ok": False, "error": "Please enter a valid Google Business Profile / Maps URL."}), 400

    business.name = name
    business.business_type = business_type
    business.google_url = google_url or None
    business.min_words = data.get("min_words", 30)
    business.max_words = data.get("max_words", 40)
    if err := commit_or_error("Could not save changes."):
        return err

    # Always regenerate QR so it uses the latest BASE_URL; failure is non-critical
    try:
        generate_qr(business)
        db.session.commit()
    except Exception:
        db.session.rollback()

    return jsonify({
        "ok": True,
        "business": {
            "id": business.id,
            "name": business.name,
            "business_type": business.business_type,
            "google_url": business.google_url,
            "slug": business.slug,
        },
    })


@app.delete("/admin/businesses/<int:business_id>")
def delete_business(business_id: int):
    business = db.session.get(Business, business_id)
    if not business:
        return not_found("Business")
    qr_filename = business.qr_filename
    db.session.delete(business)
    if err := commit_or_error("Could not delete business."):
        return err
    if qr_filename:
        try:
            os.remove(os.path.join(app.static_folder, "qrcodes", os.path.basename(qr_filename)))
        except OSError:
            pass
    return jsonify({"ok": True})


@app.post("/admin/businesses/<int:business_id>/categories")
def create_category(business_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = clean_name(data.get("name"), field="Category name")
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    if not db.session.get(Business, business_id):
        return not_found("Business")

    category = Category(business_id=business_id, name=name, is_internal=bool(data.get("is_internal", False)))
    db.session.add(category)
    if err := commit_or_error("Category already exists."):
        return err
    return jsonify({"ok": True, "category": {"id": category.id, "name": category.name, "is_internal": category.is_internal}})


@app.put("/admin/categories/<int:category_id>")
def rename_category(category_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = clean_name(data.get("name"), field="Category name")
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    category = db.session.get(Category, category_id)
    if not category:
        return not_found("Category")
    category.name = name
    return commit_or_error("Could not rename category.") or jsonify({"ok": True})


@app.delete("/admin/categories/<int:category_id>")
def delete_category(category_id: int):
    category = db.session.get(Category, category_id)
    if not category:
        return not_found("Category")
    db.session.delete(category)
    return commit_or_error("Could not delete category.") or jsonify({"ok": True})


@app.post("/admin/categories/<int:category_id>/tags")
def create_tag(category_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = clean_name(data.get("name"), field="Tag name", min_len=1, max_len=60)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    if not db.session.get(Category, category_id):
        return not_found("Category")

    tag = Tag(category_id=category_id, name=name)
    db.session.add(tag)
    if err := commit_or_error("Tag already exists."):
        return err
    return jsonify({"ok": True, "tag": {"id": tag.id, "name": tag.name, "category_id": tag.category_id}})


@app.put("/admin/tags/<int:tag_id>")
def rename_tag(tag_id: int):
    data = request.get_json(silent=True) or {}
    try:
        name = clean_name(data.get("name"), field="Tag name", min_len=1, max_len=60)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    tag = db.session.get(Tag, tag_id)
    if not tag:
        return not_found("Tag")
    tag.name = name
    return commit_or_error("Could not rename tag.") or jsonify({"ok": True})


@app.delete("/admin/tags/<int:tag_id>")
def delete_tag(tag_id: int):
    tag = db.session.get(Tag, tag_id)
    if not tag:
        return not_found("Tag")
    db.session.delete(tag)
    return commit_or_error("Could not delete tag.") or jsonify({"ok": True})


# ---------------------------------------------------------------- public routes

@app.route("/r/<slug>", methods=["GET", "POST"])
def review_page(slug: str):
    business = db.session.execute(
        select(Business).options(selectinload(Business.categories).selectinload(Category.tags)).filter_by(slug=slug)
    ).scalars().first()
    if not business:
        return render_template("errors/404.html"), 404

    form = ReviewSubmitForm()
    public_categories = [c for c in business.categories if not c.is_internal]
    if request.method == "GET":
        return render_template("public/review.html", business=business, categories=public_categories, form=form)

    back = redirect(url_for("review_page", slug=slug))
    if not form.validate_on_submit():
        flash("Please select a language.", "danger")
        return back
    language = form.language.data  # SelectField already restricts to LANGUAGES keys

    # Only require tags if the business actually has public tags to choose from
    tags = []
    public_tag_ids = {t.id for c in public_categories for t in c.tags}
    if public_tag_ids:
        try:
            selected = {int(x) for x in request.form.getlist("tags")}
        except ValueError:
            selected = set()
        if not selected:
            flash("Please choose at least one tag.", "danger")
            return back
        if not selected <= public_tag_ids:
            flash("Invalid tag selection. Please try again.", "danger")
            return back
        tags = db.session.execute(select(Tag).filter(Tag.id.in_(selected)).order_by(Tag.id)).scalars().all()
    tag_names = [t.name for t in tags]

    # 1-3 random internal categories, one random tag from each
    internal = [c for c in business.categories if c.is_internal and c.tags]
    keywords = [random.choice(c.tags).name for c in random.sample(internal, min(len(internal), random.randint(1, 3)))]

    prompt = build_prompt(business.slug, business.name, tag_names, language, keywords or None, business.min_words, business.max_words)
    try:
        review_text = generate_review_text(business.slug, prompt)
    except GeminiError as e:
        flash(str(e), "danger")
        return back
    except Exception:
        flash("AI review generation failed. Please try again.", "danger")
        return back

    submission = ReviewSubmission(business_id=business.id, rating=5, language=language, generated_review=review_text)
    submission.selected_tags = tags
    db.session.add(submission)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        flash("Could not save your review. Please try again.", "danger")
        return back

    return render_template("public/review_result.html", business=business, language=language, tags=tag_names, review_text=review_text)


# ---------------------------------------------------------------- errors

@app.errorhandler(400)
def bad_request(_e):
    return render_template("errors/400.html"), 400


@app.errorhandler(404)
def page_not_found(_e):
    return render_template("errors/404.html"), 404


@app.errorhandler(500)
def server_error(_e):
    return render_template("errors/500.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
