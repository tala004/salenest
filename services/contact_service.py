"""Contact reveals and the smart WhatsApp link. Logs clicks without personal data."""
import re
from urllib.parse import quote

from choices import CONTACT_TYPES, CURRENCY_SYMBOLS
from extensions import db
from models import ContactEvent


def log_event(event_type, product_id=None):
    if event_type not in CONTACT_TYPES:
        raise ValueError(event_type)
    db.session.add(ContactEvent(product_id=product_id, event_type=event_type))
    db.session.commit()


def digits_only(number):
    return re.sub(r"\D", "", number or "")


def whatsapp_message(product, product_url, translate):
    price = f"{product.price_display} {CURRENCY_SYMBOLS[product.currency]}"
    return translate("whatsapp.message", title=product.title, price=price, url=product_url)


def whatsapp_url(number, message=None):
    url = f"https://wa.me/{digits_only(number)}"
    if message:
        url += "?text=" + quote(message)
    return url


def reveal(seller, method):
    """Return {'value', 'href'} for a contact method the seller chose to show, else None."""
    if method not in seller.visible_contacts():
        return None
    if method == "phone":
        return {"value": seller.phone, "href": f"tel:{seller.phone.replace(' ', '')}"}
    if method == "whatsapp":
        return {"value": seller.whatsapp, "href": whatsapp_url(seller.whatsapp)}
    if method == "email":
        return {"value": seller.contact_email, "href": f"mailto:{seller.contact_email}"}
    if method == "social":
        return {"value": seller.social_link, "href": seller.social_link}
    return None
