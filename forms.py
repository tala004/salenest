"""WTForms forms. Error messages are translation keys; templates translate them."""
import re
from urllib.parse import urlparse

from flask_wtf import FlaskForm
from flask_wtf.file import FileField, MultipleFileField
from wtforms import (BooleanField, DecimalField, PasswordField, RadioField,
                     SelectField, StringField, TextAreaField)
from wtforms.validators import (DataRequired, Email, EqualTo, Length, NumberRange,
                                Optional, ValidationError)

from choices import (CITIES, CONDITIONS, CURRENCIES, CURRENCY_SYMBOLS,
                     DELIVERY_OPTIONS, REPORT_REASONS)
from i18n import translate as t

REQUIRED = "err.required"
PHONE_RE = re.compile(r"^\+?[0-9 \-]{7,20}$")


def city_choices():
    return [(c, t(f"city.{c}")) for c in CITIES]


def validate_phone(form, field):
    if field.data and not PHONE_RE.match(field.data.strip()):
        raise ValidationError("err.phone")


def validate_safe_url(form, field):
    """Social links: only plain http(s) links, never javascript: or data:."""
    if not field.data:
        return
    parsed = urlparse(field.data.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationError("err.url")


class RegisterForm(FlaskForm):
    name = StringField(validators=[DataRequired(REQUIRED), Length(2, 80, "err.length")])
    email = StringField(validators=[DataRequired(REQUIRED), Email("err.email"),
                                    Length(max=254, message="err.length")])
    password = PasswordField(validators=[DataRequired(REQUIRED),
                                         Length(8, 128, "err.password_length")])
    confirm = PasswordField(validators=[DataRequired(REQUIRED),
                                        EqualTo("password", "err.password_match")])
    city = SelectField(validators=[DataRequired(REQUIRED)])
    accept_terms = BooleanField(validators=[DataRequired("err.terms")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.city.choices = [("", t("form.choose"))] + city_choices()


class LoginForm(FlaskForm):
    email = StringField(validators=[DataRequired(REQUIRED), Email("err.email")])
    password = PasswordField(validators=[DataRequired(REQUIRED)])
    remember = BooleanField()


class ProfileForm(FlaskForm):
    name = StringField(validators=[DataRequired(REQUIRED), Length(2, 80, "err.length")])
    city = SelectField(validators=[DataRequired(REQUIRED)])
    bio = TextAreaField(validators=[Optional(), Length(max=600, message="err.length")])
    phone = StringField(validators=[Optional(), validate_phone])
    whatsapp = StringField(validators=[Optional(), validate_phone])
    contact_email = StringField(validators=[Optional(), Email("err.email"),
                                            Length(max=254, message="err.length")])
    social_link = StringField(validators=[Optional(), Length(max=300, message="err.length"),
                                          validate_safe_url])
    show_phone = BooleanField()
    show_whatsapp = BooleanField()
    show_email = BooleanField()
    show_social = BooleanField()
    avatar = FileField()
    remove_avatar = BooleanField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.city.choices = city_choices()


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField(validators=[DataRequired(REQUIRED)])
    new_password = PasswordField(validators=[DataRequired(REQUIRED),
                                             Length(8, 128, "err.password_length")])
    confirm_password = PasswordField(validators=[DataRequired(REQUIRED),
                                                 EqualTo("new_password", "err.password_match")])


class ProductForm(FlaskForm):
    title = StringField(validators=[DataRequired(REQUIRED), Length(3, 100, "err.length")])
    description = TextAreaField(validators=[DataRequired(REQUIRED),
                                            Length(10, 3000, "err.length")])
    category_id = SelectField(coerce=int, validators=[DataRequired(REQUIRED)])
    condition = SelectField(validators=[DataRequired(REQUIRED)])
    price = DecimalField(places=2, validators=[DataRequired("err.price"),
                                               NumberRange(0.01, 10_000_000, "err.price")])
    currency = SelectField(default="ILS", validators=[DataRequired(REQUIRED)])
    price_type = RadioField(default="fixed", validators=[DataRequired(REQUIRED)])
    delivery_option = SelectField(default="unspecified", validators=[DataRequired(REQUIRED)])
    city = SelectField(validators=[DataRequired(REQUIRED)])
    photos = MultipleFileField()

    def __init__(self, categories, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from i18n import get_lang
        lang = get_lang()
        self.category_id.choices = [(0, t("form.choose"))] + [
            (c.id, c.name(lang)) for c in categories]
        self.condition.choices = [(c, t(f"condition.{c}")) for c in CONDITIONS]
        self.currency.choices = [(c, f"{CURRENCY_SYMBOLS[c]} {t(f'currency.{c}')}")
                                 for c in CURRENCIES]
        self.price_type.choices = [("fixed", t("price.fixed")),
                                   ("negotiable", t("price.negotiable"))]
        self.delivery_option.choices = [(d, t(f"delivery.{d}")) for d in DELIVERY_OPTIONS]
        self.city.choices = city_choices()


class ReportForm(FlaskForm):
    reason = RadioField(validators=[DataRequired("err.reason")])
    details = TextAreaField(validators=[Optional(), Length(max=1000, message="err.length")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reason.choices = [(r, t(f"report.reason.{r}")) for r in REPORT_REASONS]


class HideProductForm(FlaskForm):
    reason = SelectField(validators=[DataRequired(REQUIRED)])
    note = TextAreaField(validators=[Optional(), Length(max=1000, message="err.length")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reason.choices = [(r, t(f"report.reason.{r}")) for r in REPORT_REASONS]
