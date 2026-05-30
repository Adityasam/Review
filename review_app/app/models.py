from __future__ import annotations

from datetime import datetime

from .extensions import db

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

    categories = db.relationship(
        "Category",
        back_populates="business",
        cascade="all, delete-orphan",
        order_by="Category.id",
    )
    reviews = db.relationship(
        "ReviewSubmission",
        back_populates="business",
        cascade="all, delete-orphan",
        order_by="ReviewSubmission.id.desc()",
    )


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("business.id"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    is_internal = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    business = db.relationship("Business", back_populates="categories")
    tags = db.relationship(
        "Tag",
        back_populates="category",
        cascade="all, delete-orphan",
        order_by="Tag.id",
    )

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
