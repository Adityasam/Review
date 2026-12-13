# ReviewPro — business review collector

Flask app behind review.yosavi.com. Each business gets a QR code; customers scan it, pick tags, and Google Gemini
drafts a review (English / Hindi / Hinglish) that they can post to the business's Google profile.

## Features
- **Admin** (`/admin/settings`, login required): add / edit / delete businesses, public tag categories and internal
  AI keywords, min/max review length, QR code + printable poster download.
- **Public review page** (`/r/<slug>`): mobile-first, tag selection, AI-generated review, copy + open Google.
- **QR codes** point at `BASE_URL/r/<slug>` and are redrawn automatically if the image file is missing.
- Admin login with a hashed password, rate-limited (5 failures / 15 min per IP).

## Setup
```
python3 -m venv venv && venv/bin/pip install -r requirements.txt
```
`.env` (not in git):
```
SECRET_KEY=...
GEMINI_API_KEY=...
GEMINI_MODEL=models/gemini-...
BASE_URL=https://review.yosavi.com
DATABASE_URL=sqlite:///review_app.db      # created in instance/
ADMIN_USERNAME=...
ADMIN_PASSWORD_HASH='...'                 # werkzeug generate_password_hash(...)
```
Run: `venv/bin/gunicorn --workers 3 --bind 127.0.0.1:8011 app:app` (see review.service) — tests: `venv/bin/python -m pytest -q`.

Not in git: `.env`, the database (`instance/`), `review_record.json` and generated QR images (`static/qrcodes/`).
