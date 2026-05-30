from __future__ import annotations

import review_app.app.public.routes as public_routes
from review_app.app.extensions import db
from review_app.app.models import Business, Category, ReviewSubmission, Tag


def test_end_to_end_review_flow(client, app, monkeypatch):
    monkeypatch.setattr(public_routes, "generate_review_text", lambda _slug, _cfg, _prompt: "Great service and a clean setup. Staff were friendly and explained everything clearly. Highly recommended.")

    resp = client.post(
        "/admin/businesses",
        data={
            "name": "Bright Dental Clinic",
            "business_type": "Clinic",
            "google_url": "https://www.google.com/maps/place/Bright",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200

    with app.app_context():
        biz = db.session.query(Business).filter_by(name="Bright Dental Clinic").first()
        assert biz is not None
        assert biz.business_type == "Clinic"

    resp = client.post(f"/admin/businesses/{biz.id}/categories", json={"name": "Staff service"})
    assert resp.status_code == 200
    category_id = resp.get_json()["category"]["id"]

    resp = client.post(f"/admin/categories/{category_id}/tags", json={"name": "Friendly"})
    assert resp.status_code == 200
    tag_id = resp.get_json()["tag"]["id"]

    resp = client.post(
        f"/r/{biz.slug}",
        data={"language": "en", "tags": [str(tag_id)]},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "Great service and a clean setup" in resp.get_data(as_text=True)

    with app.app_context():
        saved = db.session.query(ReviewSubmission).filter_by(business_id=biz.id).all()
        assert len(saved) == 1
        assert saved[0].rating == 5
        assert saved[0].selected_tags[0].id == tag_id

def test_review_flow_without_tags(client, app, monkeypatch):
    monkeypatch.setattr(public_routes, "generate_review_text", lambda _slug, _cfg, _prompt: "The service was excellent. I highly recommend this place for anyone looking for quality.")

    # Create business without tags
    resp = client.post(
        "/admin/businesses",
        data={
            "name": "No Tag Business",
            "business_type": "Shop",
            "google_url": "https://www.google.com/maps/place/Shop",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200

    with app.app_context():
        biz = db.session.query(Business).filter_by(name="No Tag Business").first()
    
    # Review without tags should work
    resp = client.post(
        f"/r/{biz.slug}",
        data={"language": "en"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "The service was excellent" in resp.get_data(as_text=True)

    with app.app_context():
        saved = db.session.query(ReviewSubmission).filter_by(business_id=biz.id).all()
        assert len(saved) == 1
        assert len(saved[0].selected_tags) == 0
