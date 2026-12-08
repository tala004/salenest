"""Fixed lists used by models, forms and filters.

Each value is stored in the database as a short code; the label shown to
people comes from translations/<lang>.json.
"""

CURRENCIES = ("ILS", "USD", "JOD")          # ILS is the default
CURRENCY_SYMBOLS = {"ILS": "₪", "USD": "$", "JOD": "د.أ"}

CONDITIONS = ("new", "like_new", "used", "handmade")
STATUSES = ("available", "sold", "hidden")
DELIVERY_OPTIONS = ("pickup", "delivery", "both", "unspecified")

REPORT_REASONS = ("violation", "scam", "prohibited", "misleading", "inappropriate")
REPORT_STATUSES = ("new", "reviewing", "handled", "rejected")

CONTACT_TYPES = ("whatsapp", "phone", "email", "social")

# ASSUMPTION: a fixed city list (open point in the spec). Codes are stored,
# names come from the translation files ("city.<code>").
CITIES = (
    "jerusalem", "ramallah", "al_bireh", "nablus", "hebron", "bethlehem",
    "jenin", "tulkarm", "qalqilya", "jericho", "salfit", "tubas", "gaza",
    "other",
)
