"""Reports, hiding products and disabling accounts. Nothing is deleted here."""
from extensions import db
from models import Report, utcnow


def create_report(product, token, reason, details=""):
    """One open report per browser per product; returns (report, created)."""
    existing = Report.query.filter(
        Report.product_id == product.id,
        Report.reporter_token == token,
        Report.status.in_(("new", "reviewing")),
    ).first()
    if existing:
        return existing, False
    report = Report(product_id=product.id, reporter_token=token,
                    reason=reason, details=(details or "").strip())
    db.session.add(report)
    db.session.commit()
    return report, True


def set_report_status(report, status, admin):
    report.status = status
    report.reviewed_by = admin.id
    report.reviewed_at = utcnow()
    db.session.commit()


def hide_product(product, reason, note=""):
    product.status = "hidden"
    product.hidden_reason = reason
    product.hidden_note = (note or "").strip()
    db.session.commit()


def unhide_product(product):
    product.status = "sold" if product.sold_at else "available"
    product.hidden_reason = None
    db.session.commit()


def set_user_active(user, active):
    user.is_active = active
    db.session.commit()
