from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import HiddenField, SelectField
from wtforms.validators import DataRequired


class ReviewSubmitForm(FlaskForm):
    rating = HiddenField(default="5")
    language = SelectField(
        "Language",
        choices=[("en", "English"), ("hi", "Hindi"), ("hinglish", "Hinglish")],
        validators=[DataRequired()],
    )
