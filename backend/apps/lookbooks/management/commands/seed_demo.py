"""
Demo content for development: the plans, services and the stylist's texts (apps/pages/content.py),
looks with placeholder images in three languages, sample screenshots and, with a flag, two test
users. Safe to run repeatedly: nothing is duplicated.

    python manage.py seed_demo            # products, looks, profile, screenshots
    python manage.py seed_demo --users    # + editor@demo.local and member@demo.local
                                          #   (password comes from DEMO_PASSWORD in .env)
    python manage.py seed_demo --reset    # delete the demo content above, then recreate it

Plans that already exist keep their texts and prices; `manage.py load_content` updates them.
"""
import io
import os
import random
import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.accounts.models import EDITOR_GROUP
from apps.billing.models import Order, Product, Subscription
from apps.lookbooks.models import Lookbook, LookItem
from apps.pages.content import PRODUCTS, PROFILE, fields, tr, translated
from apps.pages.models import Profile, Screenshot

T = Lookbook.Tier

# Which style types the demo looks suit: they show up under the test's result
STYLE_TYPES = {
    "office-not-boring": "dramatic,classic",
    "weekend-in-the-city": "gamine,natural",
    "date-night": "romantic,dramatic",
    "ukrainian-brands-autumn": "romantic,classic",
    "black-friday": "dramatic,gamine",
    "luxury-edit-evening": "romantic,dramatic,classic",
}

SHOPS = {
    "Zara": "https://www.zara.com/",
    "Mango": "https://shop.mango.com/",
    "H&M": "https://www2.hm.com/",
    "Reserved": "https://www.reserved.com/",
    "Uniqlo": "https://www.uniqlo.com/",
    "COS": "https://www.cos.com/",
    "Massimo Dutti": "https://www.massimodutti.com/",
    "Arket": "https://www.arket.com/",
    "Sandro": "https://www.sandro-paris.com/",
    "Maje": "https://www.maje.com/",
    "Ganni": "https://www.ganni.com/",
}
# Ukrainian brands in the demo point to a placeholder address: put the real links in the admin.
UA_SHOP_URL = "https://example.com/"


def piece(en, ru, uk, shop, price):
    return tr(en, ru, uk), shop, price


# (slug, tier, season, title, description, [(piece, shop, price), ...])
LOOKS = [
    ("office-not-boring", T.FREE, "autumn",
     tr("Office, not boring", "Офис без скуки", "Офіс без нудьги"),
     tr("Office outfits that are neither dull nor cold.",
        "Образы для офиса, в которых не скучно и не холодно.",
        "Образи для офісу, в яких не нудно і не холодно."),
     [piece("Pinstripe blazer", "Пиджак в полоску", "Піджак у смужку", "Mango", 89),
      piece("Bow blouse", "Блуза с бантом", "Блуза з бантом", "Zara", 39),
      piece("Pencil skirt", "Юбка-карандаш", "Спідниця-олівець", "H&M", 29),
      piece("Knitted vest", "Вязаный жилет", "В'язаний жилет", "Reserved", 35),
      piece("Tote bag", "Сумка-тоут", "Сумка-тоут", "Zara", 49)]),
    ("weekend-in-the-city", T.FREE, "spring",
     tr("Weekend in the city", "Выходные в городе", "Вихідні в місті"),
     tr("Comfortable enough for a long walk, neat enough for a café.",
        "Удобно для долгой прогулки и аккуратно для кафе.",
        "Зручно для довгої прогулянки й охайно для кав'ярні."),
     [piece("Denim jacket", "Джинсовая куртка", "Джинсова куртка", "H&M", 45),
      piece("Striped longsleeve", "Лонгслив в полоску", "Лонгслів у смужку", "Uniqlo", 20),
      piece("Wide-leg jeans", "Широкие джинсы", "Широкі джинси", "Mango", 49),
      piece("White sneakers", "Белые кеды", "Білі кеди", "Reserved", 39)]),
    ("date-night", T.FREE, "all",
     tr("Date night", "Образ на свидание", "Образ на побачення"),
     tr("A look for an evening out that feels easy to wear.",
        "Образ на вечер, в котором легко и свободно.",
        "Образ на вечір, у якому легко й вільно."),
     [piece("Satin slip skirt", "Атласная юбка-комбинация", "Атласна спідниця-комбінація", "Zara", 39),
      piece("Fine knit cardigan", "Тонкий кардиган", "Тонкий кардиган", "Mango", 45),
      piece("Slingback heels", "Слингбэки", "Слінгбеки", "Reserved", 49),
      piece("Small shoulder bag", "Маленькая сумка на плечо", "Маленька сумка на плече", "H&M", 29)]),
    # Locked looks: on the site they show only as a blurred teaser
    ("ukrainian-brands-autumn", T.SMART, "autumn",
     tr("Ukrainian brands: autumn edit", "Украинские бренды: осенняя подборка", "Українські бренди: осіння добірка"),
     tr("Local brands worth knowing, with promo codes.",
        "Локальные бренды, которые стоит знать, с промокодами.",
        "Локальні бренди, які варто знати, з промокодами."),
     [piece("Wool coat", "Шерстяное пальто", "Вовняне пальто", "Ukrainian brand", 220),
      piece("Knit dress", "Вязаное платье", "В'язана сукня", "Ukrainian brand", 120),
      piece("Leather bag", "Кожаная сумка", "Шкіряна сумка", "Ukrainian brand", 140),
      piece("Silk scarf", "Шёлковый платок", "Шовкова хустка", "Ukrainian brand", 60)]),
    ("black-friday", T.SMART, "winter",
     tr("Black Friday: what to buy and what to skip", "Black Friday: что брать, а что пропустить",
        "Black Friday: що брати, а що пропустити"),
     tr("A short list of pieces where the discount actually makes sense.",
        "Короткий список вещей, на которые скидка действительно имеет смысл.",
        "Короткий список речей, на які знижка справді має сенс."),
     [piece("Leather boots", "Кожаные ботинки", "Шкіряні черевики", "Zara", 79),
      piece("Straight-cut blazer", "Пиджак прямого кроя", "Піджак прямого крою", "Mango", 79),
      piece("Roll-neck sweater", "Свитер с горлом", "Светр із горлом", "Reserved", 39),
      piece("Down jacket", "Пуховик", "Пуховик", "Uniqlo", 99)]),
    ("luxury-edit-evening", T.SMART, "all",
     tr("Luxury edit: the evening look", "Luxury edit: вечерний образ", "Luxury edit: вечірній образ"),
     tr("One evening look from premium brands and its more affordable version.",
        "Один вечерний образ из премиум-брендов и его доступная версия.",
        "Один вечірній образ із преміум-брендів і його доступна версія."),
     [piece("Tweed jacket", "Твидовый жакет", "Твідовий жакет", "Sandro", 395),
      piece("Silk blouse", "Шёлковая блуза", "Шовкова блуза", "Maje", 225),
      piece("Wool trousers", "Шерстяные брюки", "Вовняні штани", "Massimo Dutti", 99),
      piece("Leather shoulder bag", "Кожаная сумка на плечо", "Шкіряна сумка на плече", "Ganni", 295),
      piece("Satin shirt", "Атласная рубашка", "Атласна сорочка", "COS", 89)]),
]

PENDING_LOOK = (
    "spring-first-arrivals", T.FREE, "spring",
    tr("Spring: first arrivals", "Весна: первые новинки", "Весна: перші новинки"),
    tr("A sample look waiting for your review.",
       "Пример лука, который ждёт модерации.",
       "Приклад луку, що чекає на модерацію."),
    [piece("Cropped trench", "Укороченный тренч", "Укорочений тренч", "Arket", 129),
     piece("Court shoes", "Лодочки", "Човники", "Zara", 59),
     piece("Shirt dress", "Платье-рубашка", "Сукня-сорочка", "COS", 89)],
)

# Sample screenshots (files named sample-…): grey placeholders, to be replaced with real ones in the admin
POSTS = [
    tr("Looks of the week", "Луки недели", "Луки тижня"),
    tr("Finds and sales", "Находки и распродажи", "Знахідки та розпродажі"),
    tr("Ukrainian brands", "Украинские бренды", "Українські бренди"),
    tr("Luxury edit", "Luxury edit", "Luxury edit"),
]
REVIEWS = 3

# The site palette
ESPRESSO = "#1e1b18"
CREAM = "#f6f2ed"
CARD = "#fbf8f4"
LINE = "#d8cfc3"
COPPER = "#8a5a44"
SAND = "#c9a98f"
TINT = "#efe6dd"
MUTE = "#9a8f84"
COVER_TONES = [TINT, SAND, ESPRESSO, CARD, "#e3d6c8", COPPER]
POST_TONES = [TINT, SAND, ESPRESSO, "#e3d6c8"]
ITEM_TONES = [CARD, TINT, "#f2ebe3", "#ece3d9"]


def _font(size, serif=False):
    if serif:
        paths = ("C:/Windows/Fonts/georgia.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf")
    else:
        paths = ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _is_dark(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def _jpeg(img):
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return ContentFile(buf.getvalue())


def _png(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return ContentFile(buf.getvalue())


# Garment silhouettes hanging on a hanger, drawn in a 900×1200 frame
GARMENTS = [
    # coat
    [(330, 300), (450, 340), (570, 300), (680, 360), (720, 980), (180, 980), (220, 360)],
    # dress
    [(360, 300), (450, 330), (540, 300), (580, 560), (700, 980), (200, 980), (320, 560)],
    # shirt
    [(320, 300), (450, 330), (580, 300), (740, 420), (700, 500), (620, 460), (630, 860), (270, 860), (280, 460), (200, 500), (160, 420)],
    # trousers
    [(290, 320), (610, 320), (650, 980), (500, 980), (450, 560), (400, 980), (250, 980)],
]


def make_cover(index, label):
    tone = COVER_TONES[index % len(COVER_TONES)]
    dark = _is_dark(tone)
    ink = CREAM if dark else ESPRESSO
    img = Image.new("RGB", (900, 1200), tone)
    d = ImageDraw.Draw(img)
    # hanger
    d.arc([(420, 150), (480, 210)], start=180, end=400, fill=ink, width=5)
    d.line([(450, 210), (300, 300), (600, 300), (450, 210)], fill=ink, width=5, joint="curve")
    garment = GARMENTS[index % len(GARMENTS)]
    d.polygon(garment, fill=CARD if dark else CREAM, outline=ink, width=4)
    # the coat and the shirt get a placket with copper buttons, the trousers a centre seam
    if garment is GARMENTS[0] or garment is GARMENTS[2]:
        bottom = 975 if garment is GARMENTS[0] else 855
        d.line([(450, 335), (450, bottom)], fill=LINE, width=3)
        for y in range(420, bottom - 60, 90):
            d.ellipse([(462, y), (478, y + 16)], fill=COPPER)
    elif garment is GARMENTS[3]:
        d.line([(450, 325), (450, 555)], fill=LINE, width=3)
    d.text((70, 1060), label, font=_font(56, serif=True), fill=ink)
    return _jpeg(img)


def make_item(index, shop):
    tone = ITEM_TONES[index % len(ITEM_TONES)]
    img = Image.new("RGB", (720, 900), tone)
    d = ImageDraw.Draw(img)
    shape = index % 4
    if shape == 0:
        d.polygon([(260, 180), (460, 180), (540, 700), (180, 700)], outline=ESPRESSO, width=4)
    elif shape == 1:
        d.rounded_rectangle([(200, 330), (520, 640)], radius=30, outline=ESPRESSO, width=4)
        d.arc([(270, 220), (450, 420)], start=180, end=360, fill=ESPRESSO, width=4)
    elif shape == 2:
        d.ellipse([(210, 380), (510, 560)], outline=ESPRESSO, width=4)
        d.rectangle([(230, 470), (490, 560)], outline=ESPRESSO, width=4)
    else:
        d.rectangle([(250, 170), (470, 720)], outline=ESPRESSO, width=4)
        d.line([(360, 170), (360, 720)], fill=COPPER, width=3)
    d.text((40, 820), shop.upper(), font=_font(32), fill=ESPRESSO)
    return _jpeg(img)


def make_post(index):
    """A phone-sized placeholder of a Telegram post: picture block and grey lines, no text."""
    img = Image.new("RGB", (540, 960), CARD)
    d = ImageDraw.Draw(img)
    d.rectangle([(0, 0), (540, 90)], fill=ESPRESSO)
    d.ellipse([(28, 22), (74, 68)], fill=SAND)
    d.rounded_rectangle([(92, 32), (300, 52)], radius=8, fill="#4a423b")
    tone = POST_TONES[index % len(POST_TONES)]
    d.rounded_rectangle([(32, 130), (508, 600)], radius=18, fill=tone)
    d.text((56, 150), "SAMPLE", font=_font(26), fill=CREAM if _is_dark(tone) else MUTE)
    for i, width in enumerate((440, 400, 460, 300)):
        d.rounded_rectangle([(32, 640 + i * 44), (32 + width, 662 + i * 44)], radius=8, fill=LINE)
    d.rounded_rectangle([(32, 830), (508, 880)], radius=12, outline=LINE, width=2)  # the link button
    return _png(img)


def make_review(index):
    """A phone-sized placeholder of a chat with a client: grey bubbles, no words."""
    img = Image.new("RGB", (540, 960), TINT)
    d = ImageDraw.Draw(img)
    d.rectangle([(0, 0), (540, 90)], fill=CARD)
    d.ellipse([(28, 22), (74, 68)], fill=LINE)
    d.text((96, 30), "SAMPLE", font=_font(26), fill=MUTE)
    y = 130
    rng = random.Random(index)
    for i in range(6):
        mine = i % 2 == 1
        width = rng.randint(220, 400)
        height = rng.choice((70, 110, 150))
        x1 = 540 - 28 - width if mine else 28
        d.rounded_rectangle([(x1, y), (x1 + width, y + height)], radius=22, fill=SAND if mine else CARD)
        for j in range(height // 40):
            d.rounded_rectangle([(x1 + 20, y + 20 + j * 36), (x1 + width - 40, y + 36 + j * 36)], radius=6,
                                fill="#b69277" if mine else LINE)
        y += height + 24
        if y > 860:
            break
    return _png(img)


class Command(BaseCommand):
    help = "Fills the database with demo plans, looks, the stylist profile and screenshots for development."

    def add_arguments(self, parser):
        parser.add_argument("--users", action="store_true", help="Create the test editor and member")
        parser.add_argument("--reset", action="store_true", help="Recreate the demo content")

    def handle(self, *args, **options):
        if options["reset"]:
            self._reset()
        call_command("setup_roles", stdout=self.stdout)
        self._products()
        random.seed(7)
        for i, data in enumerate(LOOKS):
            self._look(i, data, Lookbook.Status.APPROVED)
        self._look(len(LOOKS), PENDING_LOOK, Lookbook.Status.PENDING)
        self._profile()
        self._screenshots()
        if options["users"]:
            self._users()
        self.stdout.write(self.style.SUCCESS("Demo data is ready."))

    def _reset(self):
        slugs = [look[0] for look in LOOKS] + [PENDING_LOOK[0]]
        for lb in Lookbook.objects.filter(slug__in=slugs):
            for item in lb.items.all():
                item.image.delete(save=False)
            lb.cover.delete(save=False)
            lb.delete()
        Order.objects.filter(order_id__startswith="demo_").delete()
        Subscription.objects.filter(order_id__startswith="demo_").delete()
        Product.objects.filter(slug__in=[p["slug"] for p in PRODUCTS]).delete()
        for shot in Screenshot.objects.filter(image__contains="/sample-"):
            shot.image.delete(save=False)
            shot.delete()
        # The profile is left alone: it may already hold the real texts and photos.

    def _products(self):
        for data in PRODUCTS:
            data = dict(data)
            slug = data.pop("slug")
            _, created = Product.objects.get_or_create(slug=slug, defaults=fields(data))
            self.stdout.write(f"{'+' if created else '='} product {slug}")

    def _look(self, index, data, status):
        slug, tier, season, title, description, items = data
        types = STYLE_TYPES.get(slug, "")
        if Lookbook.objects.filter(slug=slug).exists():
            Lookbook.objects.filter(slug=slug, style_types="").update(style_types=types)
            self.stdout.write(f"= look {slug}")
            return
        lb = Lookbook(
            slug=slug, tier=tier, season=season, status=status, style_types=types,
            **translated("title", title), **translated("description", description),
        )
        lb.cover.save(f"{slug}.jpg", make_cover(index, f"Look {index + 1:02d}"), save=False)
        lb.save()
        for pos, (item_title, shop, price) in enumerate(items):
            item = LookItem(
                lookbook=lb, position=pos, shop=shop, price=price, url=SHOPS.get(shop, UA_SHOP_URL),
                **translated("title", item_title),
            )
            item.image.save(f"{slug}-{pos}.jpg", make_item(pos + index, shop), save=False)
            item.clicks_count = random.randint(0, 140) if status == Lookbook.Status.APPROVED else 0
            item.save()
        self.stdout.write(f"+ look {slug} ({tier}, {len(items)} pieces)")

    def _profile(self):
        if Profile.objects.exists():
            self.stdout.write("= stylist profile")
            return
        Profile(**fields(PROFILE)).save()
        self.stdout.write("+ stylist profile (no photos yet)")

    def _screenshots(self):
        if Screenshot.objects.exists():
            self.stdout.write("= screenshots")
            return
        for i, caption in enumerate(POSTS):
            shot = Screenshot(kind=Screenshot.Kind.POST, position=i, **translated("caption", caption))
            shot.image.save(f"sample-post-{i}.png", make_post(i), save=False)
            shot.save()
        for i in range(REVIEWS):
            shot = Screenshot(kind=Screenshot.Kind.REVIEW, position=i)
            shot.image.save(f"sample-review-{i}.png", make_review(i), save=False)
            shot.save()
        self.stdout.write(f"+ {len(POSTS)} sample posts, {REVIEWS} sample reviews")

    def _users(self):
        password = os.environ.get("DEMO_PASSWORD")  # .env is already loaded by settings.py
        if not password:
            raise CommandError("Set DEMO_PASSWORD in .env to create the test users.")
        User = get_user_model()
        confirmed = {"email_confirmed_at": timezone.now()}  # no mailbox behind these addresses

        editor, created = User.objects.get_or_create(email="editor@demo.local", defaults={"is_staff": True, **confirmed})
        if created:
            editor.set_password(password)
            editor.save()
        editor.groups.add(Group.objects.get(name=EDITOR_GROUP))

        member, created = User.objects.get_or_create(email="member@demo.local", defaults=confirmed)
        if created:
            member.set_password(password)
            member.save()
        if not Subscription.objects.filter(user=member).exists():
            Subscription.objects.create(
                user=member, product=Product.objects.get(slug="smart"),
                order_id=f"demo_{uuid.uuid4().hex}", status="active",
                current_period_end=timezone.now() + timedelta(days=30),
            )
        self.stdout.write("+ editor@demo.local (editor), member@demo.local (Smart subscription)")
