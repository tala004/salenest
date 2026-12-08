"""Demo data so the site never looks empty.

    flask --app app seed --reset

Demo accounts (development only):
    admin@salenest.example  / admin12345
    sara@salenest.example   / seller12345   (and the other sellers below, same password)

Product photos come from seed_images/ (supplied by the project owner).
"""
import random
from pathlib import Path
from datetime import timedelta
from decimal import Decimal

from PIL import Image as PILImage, ImageOps

from extensions import db
from models import Category, ContactEvent, Image, Product, Report, User, utcnow
from services.image_service import save_pil_image

CATEGORIES = [
    ("electronics", "إلكترونيات", "Electronics"),
    ("phones", "موبايلات", "Phones"),
    ("furniture", "أثاث", "Furniture"),
    ("home-kitchen", "أدوات منزلية ومطبخ", "Home & kitchen"),
    ("fashion", "ملابس وإكسسوارات", "Clothes & accessories"),
    ("books", "كتب ومستلزمات دراسية", "Books & study supplies"),
    ("kids", "أطفال وألعاب", "Kids & toys"),
    ("handmade", "أشغال يدوية", "Handmade"),
    ("other", "أخرى", "Other"),
]

SELLERS = [
    dict(name="سارة الخطيب", email="sara@salenest.example", city="ramallah",
         bio="ديكور بيت ناعم بألوان الباستيل. أغراض نظيفة ومحفوظة، والاستلام من رام الله.",
         whatsapp="+970599000001", show_whatsapp=True, phone="0599000001", show_phone=True),
    dict(name="Lina's Handmade", email="lina@salenest.example", city="nablus",
         bio="قطع سيراميك وصلصال مصنوعة ومرسومة يدويًا. Handmade clay & ceramics, made with love.",
         whatsapp="+970599000002", show_whatsapp=True,
         social_link="https://instagram.com/example", show_social=True),
    dict(name="نور حداد", email="noor@salenest.example", city="hebron",
         bio="ملابس نسائية بحالة ممتازة وقطع جديدة بمقاسات مختلفة.",
         whatsapp="+970599000003", show_whatsapp=True,
         contact_email="noor.contact@example.com", show_email=True),
    dict(name="Maya's Corner", email="maya@salenest.example", city="bethlehem",
         bio="Cute storage and accessories for bedrooms and vanity tables. توصيل داخل بيت لحم.",
         phone="+970599000004", show_phone=True, whatsapp="+970599000004", show_whatsapp=True),
]

# (seller index, category slug, title, description, price, currency, condition,
#  negotiable, delivery, photo file in seed_images/)
PRODUCTS = [
    (0, "home-kitchen", "مصباح طاولة بشكل زهور التوليب",
     "مصباح طاولة بتصميم زهور معلّقة باللون الوردي وساق خضراء، قاعدة خشبية. إضاءة دافئة مناسبة لغرفة النوم أو المكتب. جديد بالكرتونة.",
     85, "ILS", "new", False, "both", "tulip-lamp.jpg"),
    (0, "home-kitchen", "Flower night lamp",
     "Bedside lamp with a scalloped flower shade and a little flower on the stem. Soft warm light, USB powered. Used for a few weeks only.",
     65, "ILS", "like_new", True, "pickup", "flower-night-lamp.jpg"),
    (0, "home-kitchen", "ساعة حائط بشكل وردة",
     "ساعة حائط وردية على شكل وردة، قطرها 30 سم تقريبًا، صامتة بدون صوت تكتكة. تحتاج بطارية AA واحدة.",
     55, "ILS", "new", False, "delivery", "flower-clock.jpg"),
    (0, "furniture", "سجادة باتشورك بألوان الباستيل",
     "سجادة ناعمة بنقوش مربعات وورود ودوامات بألوان وردي وأزرق وأصفر. المقاس 160×230 سم. مستعملة سنة، مغسولة ونظيفة.",
     320, "ILS", "used", True, "pickup", "patchwork-rug.jpg"),
    (3, "kids", "خزانة أدراج للأطفال برسومات فراشات",
     "خزانة خشب بثلاثة أدراج باللون الأبيض والزهري، عليها رسومات فراشات وحلزون ودعسوقة. الارتفاع 60 سم. فيها خدوش بسيطة من الاستعمال.",
     280, "ILS", "used", True, "pickup", "kids-drawers.jpg"),
    (2, "fashion", "طقم كنزة كحلية مع تنورة مورّدة",
     "كنزة صوف كحلية بأكمام واسعة مع تنورة طويلة بكسرات ونقشة ورود صغيرة. مقاس M، لبس مرة واحدة.",
     120, "ILS", "like_new", True, "both", "sweater-skirt-set.jpg"),
    (2, "fashion", "Lace-trim knitted cardigan",
     "Cream knitted cardigan with pearl buttons, a tie waist and a lace hem. One size (fits S–M). Brand new with tags.",
     95, "ILS", "new", False, "both", "lace-cardigan.jpg"),
    (2, "fashion", "بلوزة خمرية بياقة دانتيل",
     "بلوزة طويلة باللون الخمري مع ياقة وأطراف دانتيل. مقاس L، القماش ناعم ولا يحتاج كوي.",
     30, "USD", "like_new", False, "both", "burgundy-dress.jpg"),
    (1, "handmade", "صحن سيراميك للإكسسوارات مع دبدوب",
     "صحن سيراميك أخضر بنجوم مرسومة يدويًا مع دبدوب صغير. مناسب للخواتم والأقراط. كل قطعة فريدة بتفاصيل مختلفة قليلًا.",
     70, "ILS", "handmade", True, "delivery", "ceramic-trinket-dish.jpg"),
    (1, "handmade", "علب محارم سيراميك مرسومة باليد",
     "علب محارم من السيراميك بألوان وردي وأخضر وكريمي، مرسومة يدويًا بورود صغيرة وفيونكة. السعر للعلبة الواحدة.",
     60, "ILS", "handmade", False, "both", "ceramic-tissue-boxes.jpg"),
    (3, "home-kitchen", "Bow makeup brush holder",
     "Pink brush holder shaped like a bow, two compartments. Brushes not included. New.",
     40, "ILS", "new", False, "delivery", "bow-brush-holder.jpg"),
    (3, "fashion", "صندوق مجوهرات وردي بطبقات ومرآة",
     "صندوق مجوهرات جلد وردي بثلاث طبقات وأدراج ومرآة داخلية، مع قفل صغير. جديد.",
     25, "JOD", "new", False, "both", "jewelry-box.jpg"),
    (2, "fashion", "حقيبة مكياج مبطّنة بتطريز توليب",
     "حقيبة مكياج قطنية مبطّنة باللون الأبيض مع تطريز زهرة توليب وردية ومقبض. حجم متوسط يتسع لأغراض يومية.",
     50, "ILS", "new", False, "delivery", "tulip-cosmetic-bag.jpg"),
]

PHOTOS_DIR = Path(__file__).resolve().parent / "seed_images"


def run_seed(reset=False):
    if reset:
        db.drop_all()
    db.create_all()
    if Category.query.first():
        print("Data already present. Use --reset to rebuild.")
        return

    cats = {}
    for i, (slug, ar, en) in enumerate(CATEGORIES):
        cats[slug] = Category(slug=slug, name_ar=ar, name_en=en, sort_order=i)
        db.session.add(cats[slug])

    admin = User(name="مشرف SaleNest", email="admin@salenest.example", city="ramallah",
                 role="admin", is_verified=True)
    admin.set_password("admin12345")
    db.session.add(admin)

    now = utcnow()
    sellers = []
    for i, data in enumerate(SELLERS):
        u = User(**data)
        u.set_password("seller12345")
        u.created_at = now - timedelta(days=90 - i * 15)
        db.session.add(u)
        sellers.append(u)
    db.session.flush()

    products = []
    for n, (si, cat, title, desc, price, cur, cond, neg, deliv, photo) in enumerate(PRODUCTS):
        p = Product(seller=sellers[si], category=cats[cat], title=title, description=desc,
                    price=Decimal(price), currency=cur, condition=cond, is_negotiable=neg,
                    delivery_option=deliv, city=sellers[si].city, views=random.randint(5, 140))
        p.created_at = p.updated_at = now - timedelta(days=len(PRODUCTS) - n, hours=n * 3)
        with PILImage.open(PHOTOS_DIR / photo) as img:
            name = save_pil_image(ImageOps.exif_transpose(img).convert("RGB"))
        p.images.append(Image(filename=name, sort_order=0, alt_text=title))
        db.session.add(p)
        products.append(p)
    db.session.flush()

    # One sold item and two open reports, so every screen has something to show.
    products[6].status, products[6].sold_at = "sold", now - timedelta(days=1)
    db.session.add_all([
        Report(product=products[10], reporter_token="demo-token-1", reason="misleading",
               details="الصورة تبدو من موقع آخر وليست للمنتج الحقيقي."),
        Report(product=products[3], reporter_token="demo-token-2", reason="scam",
               details="طلب مني تحويل عربون قبل المعاينة."),
    ])
    for p in products[:12]:
        for _ in range(random.randint(0, 6)):
            db.session.add(ContactEvent(product_id=p.id,
                                        event_type=random.choice(["whatsapp", "phone"])))
    db.session.commit()
    print(f"Seeded {len(CATEGORIES)} categories, {len(SELLERS)} sellers, 1 admin, "
          f"{len(PRODUCTS)} products.")
