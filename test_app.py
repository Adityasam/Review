import os

os.environ["DATABASE_URL"] = "sqlite://"  # in-memory, keeps instance/review_app.db untouched

import app as review_app
from werkzeug.security import generate_password_hash

flask_app = review_app.app
flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)


def test_end_to_end_review_flow(monkeypatch):
    monkeypatch.setattr(review_app, "generate_review_text", lambda _slug, _prompt: "Great service and friendly staff.")
    client = flask_app.test_client()
    with client.session_transaction() as sess:
        sess["admin"] = "test"

    resp = client.post("/admin/businesses", data={
        "name": "Zz Test Clinic", "business_type": "Clinic",
        "google_url": "https://www.google.com/maps/place/ZzTest", "min_words": 30, "max_words": 40,
    }, follow_redirects=True)
    assert resp.status_code == 200 and "Zz Test Clinic" in resp.get_data(as_text=True)

    with flask_app.app_context():
        biz = review_app.Business.query.filter_by(name="Zz Test Clinic").one()
        biz_id, slug = biz.id, biz.slug
    assert os.path.exists(os.path.join(flask_app.static_folder, "qrcodes", f"{slug}.png"))

    cat_id = client.post(f"/admin/businesses/{biz_id}/categories", json={"name": "Staff"}).get_json()["category"]["id"]
    tag_id = client.post(f"/admin/categories/{cat_id}/tags", json={"name": "Friendly"}).get_json()["tag"]["id"]
    assert client.put(f"/admin/tags/{tag_id}", json={"name": "Very friendly"}).get_json()["ok"]

    # tags required when business has public tags
    assert client.post(f"/r/{slug}", data={"language": "en"}).status_code == 302
    resp = client.post(f"/r/{slug}", data={"language": "en", "tags": [str(tag_id)]})
    assert "Great service and friendly staff." in resp.get_data(as_text=True)

    with flask_app.app_context():
        saved = review_app.ReviewSubmission.query.filter_by(business_id=biz_id).one()
        assert saved.selected_tags[0].id == tag_id

    assert client.delete(f"/admin/businesses/{biz_id}").get_json()["ok"]
    assert client.get(f"/r/{slug}").status_code == 404


def test_admin_requires_login(monkeypatch):
    monkeypatch.setitem(flask_app.config, "ADMIN_USERNAME", "admin")
    monkeypatch.setitem(flask_app.config, "ADMIN_PASSWORD_HASH", generate_password_hash("s3cret"))
    review_app._login_fails.clear()
    client = flask_app.test_client()

    resp = client.get("/admin/settings")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]
    assert client.delete("/admin/businesses/1").status_code == 401
    assert client.post("/login", data={"username": "admin", "password": "wrong"}).status_code == 401

    resp = client.post("/login", data={"username": "Admin", "password": "s3cret", "next": "/admin/settings"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/admin/settings")
    assert client.get("/admin/settings").status_code == 200
    assert client.post("/login", data={"next": "//evil.example"}).headers["Location"].endswith("/admin/settings")

    client.post("/logout")
    assert client.get("/admin/settings").status_code == 302

    review_app._login_fails.clear()
    other = flask_app.test_client()
    for _ in range(review_app.LOGIN_MAX_FAILS):
        other.post("/login", data={"username": "admin", "password": "nope"})
    assert "Too many attempts" in other.post("/login", data={"username": "admin", "password": "s3cret"}).get_data(as_text=True)
    review_app._login_fails.clear()
