# SaleNest · سيل نِست

> جديد، مستعمل، وشغل يدوي… كله بمكان واحد · New, pre-loved & handmade — all in one nest

سوق محلي ثنائي اللغة (عربي/English) لعرض المنتجات الجديدة والمستعملة والأشغال اليدوية. المشتري يتصفح ويتواصل بدون حساب، والبائع ينشر ويدير إعلاناته، والمشرف يراجع البلاغات ويخفي المخالف.

A bilingual local marketplace built with Flask. Buyers browse and contact sellers with no account; sellers list and manage items; admins review reports and hide listings.

## التشغيل · Run locally

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then set SECRET_KEY
flask --app app seed --reset      # tables + demo data
flask --app app run --debug       # http://127.0.0.1:5000 (landing page; the market is /home)
```

Demo accounts (development only):

| Role | Email | Password |
|---|---|---|
| Admin | admin@salenest.example | admin12345 |
| Seller | sara@salenest.example | seller12345 |

Other demo sellers: lina@, noor@, maya@salenest.example (same password).

Other commands:

```bash
flask --app app init-db         # create empty tables only
flask --app app create-admin    # make a real admin account
python -m pytest -q             # run the tests
```

## البنية · Structure

```
app.py               create_app, template helpers, CLI commands
config.py            settings (secrets from .env)
extensions.py        db, login_manager, csrf
security.py          safe redirects, rate limits, secret key, CSP headers
models.py            users, categories, products, images, reports, contact_events
forms.py             Flask-WTF forms (error messages are translation keys)
choices.py           fixed lists: currencies, conditions, cities, report reasons
i18n.py              t("key") from translations/ar.json and en.json
services/            image_service, contact_service, moderation_service
routes/              auth, products, sellers, reports, admin (Blueprints)
templates/           Jinja pages
static/css/theme.css colour palette «واحة الثقة» + dark mode variables
static/js/app.js     menu, dark mode, contact reveal, share, previews
uploads/             product photos (kept out of Git)
seed.py              demo data (photos in seed_images/)
seed_images/         real product photos used by seed.py
tests/               35 functional tests
```

## قرارات تقنية · Technical notes

- **Contact privacy:** phone, email and links are never in the HTML. A click sends a POST (with CSRF) that returns the value and records a `contact_events` row. WhatsApp opens `wa.me` with the ready message and the product link.
- **Images:** the real type is checked with Pillow (JPG, PNG, WEBP only), max 5 MB each, max 4 per product, random names, resized to 1600 px plus a 480 px thumbnail, re-encoded as WEBP so EXIF/GPS data is dropped.
- **Currency filter:** the price range needs a chosen currency; price sorting without one sorts inside each currency (ILS, then USD, then JOD). Prices are never converted.
- **Landing page:** `/` is a standalone landing page (templates/landing.html, static/css/landing.css, static/js/landing.js) with live numbers and the latest products; the market home is `/home`. Motion stops with `prefers-reduced-motion`.
- **Seller profile:** sellers edit their details, upload a square profile photo (same checks as product photos) and change their password. New columns are added to an existing database on start-up (`upgrade_schema` in app.py), so no re-seed is needed.
- **Filters in the URL:** every filter, sort and page is a query parameter, so a search can be shared.
- **Moderation:** admins hide a listing (never delete), record an internal note and a general reason that the seller sees; disabling an account hides its listings and logs it out.
- **Reports** need no account: a random browser token (cookie) prevents duplicate open reports.
- **Security:** Werkzeug password hashing, CSRF on every form, ownership checks on edit/sold/delete, admin routes behind a separate role, safe `http(s)` social links only, secure cookies in production (`COOKIE_SECURE=1`).
  - Rate limits (per visitor, in memory): login 20 tries / 15 min (10 per email), sign-up 5 / hour, contact reveals 30 / 10 min, reports 10 / hour, password change 10 / 15 min.
  - Changing the password logs out every other browser (the login cookie carries a stamp of the password).
  - Redirects (`next=`, "go back") only stay inside the site.
  - Content-Security-Policy with a per-request nonce (no inline event handlers), HSTS when `COOKIE_SECURE=1`, `X-Frame-Options: DENY`, `nosniff`.
  - Uploads: decompression-bomb guard (max 40 megapixels) besides the type and size checks.
  - No `SECRET_KEY` in `.env` (or the example value)? A random key is created once in `.secret_key` (ignored by Git).

## النشر على PythonAnywhere · Deploying

1. Upload the code (Git), create a virtualenv and `pip install -r requirements.txt`.
2. Create `.env` with a real `SECRET_KEY`, `COOKIE_SECURE=1`, `TRUST_PROXY=1`, `SITE_URL`, and an `UPLOAD_FOLDER` outside the code folder. Never turn on debug on the live site (leave `FLASK_DEBUG` unset), and force HTTPS in the Web tab.
3. WSGI file: `from app import app as application`.
4. Run `flask --app app init-db` (or `seed`) once, then add a static mapping `/static/` → `static/`.
