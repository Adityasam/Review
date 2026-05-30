from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import IntegerField, StringField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, URL


class BusinessCreateForm(FlaskForm):
    name = StringField("Business name", validators=[DataRequired(), Length(min=2, max=120)])
    business_type = StringField("Business type", validators=[Optional(), Length(min=2, max=60)])
    google_url = StringField("Google Business Profile URL", validators=[Optional(), Length(max=500), URL()])
    min_words = IntegerField("Min Words", default=30, validators=[DataRequired(), NumberRange(min=5, max=200)])
    max_words = IntegerField("Max Words", default=40, validators=[DataRequired(), NumberRange(min=5, max=200)])
