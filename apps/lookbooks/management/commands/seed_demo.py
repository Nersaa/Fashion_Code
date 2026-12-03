"""
Демо-наполнение для разработки: тарифы, лукбуки с картинками-заглушками и (по флагу)
два тестовых пользователя. Запускать можно сколько угодно раз, дубликаты не создаются.

    python manage.py seed_demo            # тарифы + лукбуки
    python manage.py seed_demo --users    # + editor@demo.local и member@demo.local
                                          #   (пароль берётся из DEMO_PASSWORD в .env)
    python manage.py seed_demo --reset    # удалить демо-лукбуки и создать заново
"""
import io
import os
import random
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageDraw, ImageFont

from apps.accounts.models import EDITOR_GROUP
from apps.billing.models import Order, Product
from apps.lookbooks.models import Lookbook, LookItem

PRODUCTS = [
    dict(
        slug="season", name="Сезон", kind=Product.Kind.PASS, price=29, price_note="за сезон", access_days=92,
        tagline="Разовая оплата, без автопродления", is_featured=True, position=1,
        features="Все закрытые лукбуки сезона\nСсылка на каждую вещь\nНовые образы каждую неделю\nДоступ на 3 месяца",
    ),
    dict(
        slug="monthly", name="Помесячно", kind=Product.Kind.SUBSCRIPTION, price=5, price_note="в месяц",
        tagline="Продлевается сама, отменить можно в кабинете", position=2,
        features="Все закрытые лукбуки\nСсылка на каждую вещь\nОтмена в любой момент",
    ),
    dict(
        slug="consultation", name="Личная консультация", kind=Product.Kind.SERVICE, price=90,
        price_note="60 минут, Zoom", tagline="Разбор гардероба и персональные рекомендации", position=3,
        features="Час в Zoom со стилистом\nРазбор фигуры и гардероба\nПодборка вещей лично под вас",
    ),
]

SHOPS = {
    "Zara": "https://www.zara.com/",
    "COS": "https://www.cos.com/",
    "Mango": "https://shop.mango.com/",
    "H&M": "https://www2.hm.com/",
    "Massimo Dutti": "https://www.massimodutti.com/",
    "Arket": "https://www.arket.com/",
    "& Other Stories": "https://www.stories.com/",
    "Uniqlo": "https://www.uniqlo.com/",
}

LOOKBOOKS = [
    ("zimnyaya-kapsula", "Зимняя капсула: 12 вещей, 30 образов", "winter", True,
     "Двенадцать вещей, которые сочетаются между собой. Тёплые, но без эффекта пяти слоёв.",
     [("Пальто-халат из шерсти", "Massimo Dutti", 199), ("Кашемировый джемпер", "COS", 89),
      ("Прямые джинсы", "Arket", 69), ("Сапоги-трубы", "Zara", 79), ("Шарф крупной вязки", "H&M", 25),
      ("Брюки палаццо", "Mango", 49), ("Водолазка в рубчик", "Uniqlo", 19), ("Сумка-хобо", "& Other Stories", 95)]),
    ("palto-i-puhoviki", "Пальто и пуховики до 150 €", "winter", True,
     "Верхняя одежда, которая выглядит дороже своей цены. Примерено на рост 160 и 178.",
     [("Двубортное пальто", "Mango", 139), ("Короткий пуховик", "Uniqlo", 99), ("Пальто oversize", "Zara", 129),
      ("Стёганая куртка", "Arket", 149), ("Пуховик-одеяло", "H&M", 89), ("Пальто из букле", "COS", 150)]),
    ("black-friday", "Black Friday: что брать, а что пропустить", "winter", True,
     "Короткий список вещей, на которые скидка действительно имеет смысл.",
     [("Кожаные ботинки", "Massimo Dutti", 119), ("Кардиган из альпаки", "& Other Stories", 79),
      ("Юбка миди сатин", "Zara", 39), ("Пиджак прямого кроя", "Mango", 79), ("Ремень с пряжкой", "COS", 35),
      ("Свитер с горлом", "Arket", 59), ("Шапка-бини", "Uniqlo", 15)]),
    ("bazovyj-garderob", "Базовый гардероб: с чего начать", "all", False,
     "Бесплатный пример: пять вещей, с которых стоит собирать гардероб.",
     [("Белая рубашка", "COS", 59), ("Тренч", "Mango", 99), ("Прямые брюки", "Zara", 45),
      ("Лоферы", "& Other Stories", 89), ("Футболка плотная", "Uniqlo", 15)]),
    ("ofis-bez-skuki", "Офис без скуки", "autumn", True,
     "Образы для офиса, в которых не скучно и в которых не холодно.",
     [("Костюм в полоску", "Massimo Dutti", 229), ("Блуза с бантом", "Zara", 39), ("Юбка-карандаш", "Mango", 45),
      ("Мокасины", "Arket", 99), ("Жилет вязаный", "H&M", 29), ("Сумка-тоут", "COS", 115)]),
    ("prazdnichnye-obrazy", "Праздничные образы", "winter", True,
     "Новый год и корпоративы: блеск без перебора.",
     [("Платье с пайетками", "& Other Stories", 129), ("Атласные брюки", "Zara", 49),
      ("Серьги-капли", "Mango", 19), ("Туфли мюли", "Massimo Dutti", 89), ("Жакет из бархата", "H&M", 59)]),
]

PENDING_LOOKBOOK = (
    "vesna-pervye-novinki", "Весна: первые новинки", "spring", True,
    "Пример лукбука, который ждёт твоей модерации.",
    [("Тренч укороченный", "Arket", 129), ("Лодочки", "Zara", 59), ("Платье-рубашка", "COS", 89)],
)

COVER_TONES = ["#1a1a1a", "#d8d2c9", "#7d1f1f", "#c7d2e9", "#e9d6dc", "#3b3b3b", "#b9a89a"]
ITEM_TONES = ["#efedea", "#e6e1da", "#ece3e6", "#e3e8f0", "#ebe8e3"]


def _font(size):
    for path in ("C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _contrast(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 140 else "#111111"


def _jpeg(img):
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return ContentFile(buf.getvalue())


def make_cover(index, label):
    tone = COVER_TONES[index % len(COVER_TONES)]
    ink = _contrast(tone)
    img = Image.new("RGB", (900, 1200), tone)
    d = ImageDraw.Draw(img)
    # «вешалка» и силуэт пальто
    d.line([(450, 150), (450, 210)], fill=ink, width=6)
    d.arc([(410, 110), (490, 190)], start=180, end=360, fill=ink, width=6)
    d.polygon([(300, 260), (600, 260), (700, 960), (200, 960)], outline=ink, width=6)
    d.line([(450, 260), (450, 960)], fill=ink, width=3)
    d.text((70, 1040), label, font=_font(64), fill=ink)
    return _jpeg(img)


def make_item(index, shop):
    tone = ITEM_TONES[index % len(ITEM_TONES)]
    img = Image.new("RGB", (720, 900), tone)
    d = ImageDraw.Draw(img)
    shape = index % 4
    ink = "#2a2a2a"
    if shape == 0:
        d.polygon([(260, 180), (460, 180), (540, 700), (180, 700)], outline=ink, width=5)
    elif shape == 1:
        d.rounded_rectangle([(200, 330), (520, 640)], radius=30, outline=ink, width=5)
        d.arc([(270, 220), (450, 420)], start=180, end=360, fill=ink, width=5)
    elif shape == 2:
        d.ellipse([(210, 380), (510, 560)], outline=ink, width=5)
        d.rectangle([(230, 470), (490, 560)], outline=ink, width=5)
    else:
        d.rectangle([(250, 170), (470, 720)], outline=ink, width=5)
        d.line([(360, 170), (360, 720)], fill=ink, width=3)
    d.text((40, 820), shop.upper(), font=_font(34), fill=ink)
    return _jpeg(img)


class Command(BaseCommand):
    help = "Наполняет базу демо-тарифами и лукбуками для разработки."

    def add_arguments(self, parser):
        parser.add_argument("--users", action="store_true", help="Создать тестовых editor и member")
        parser.add_argument("--reset", action="store_true", help="Пересоздать демо-лукбуки и тарифы")

    def handle(self, *args, **options):
        if options["reset"]:
            slugs = [lb[0] for lb in LOOKBOOKS] + [PENDING_LOOKBOOK[0]]
            for lb in Lookbook.objects.filter(slug__in=slugs):
                for item in lb.items.all():
                    item.image.delete(save=False)
                lb.cover.delete(save=False)
                lb.delete()
            Order.objects.filter(stripe_checkout_session_id__startswith="demo_").delete()
            Product.objects.filter(slug__in=[p["slug"] for p in PRODUCTS]).delete()

        call_command("setup_roles", stdout=self.stdout)
        self._products()
        random.seed(7)
        for i, data in enumerate(LOOKBOOKS):
            self._lookbook(i, data, Lookbook.Status.APPROVED)
        self._lookbook(len(LOOKBOOKS), PENDING_LOOKBOOK, Lookbook.Status.PENDING)
        if options["users"]:
            self._users()
        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))

    def _products(self):
        for data in PRODUCTS:
            data = dict(data)
            slug = data.pop("slug")
            _, created = Product.objects.get_or_create(slug=slug, defaults=data)
            self.stdout.write(f"{'+' if created else '='} тариф {slug}")

    def _lookbook(self, index, data, status):
        slug, title, season, premium, description, items = data
        if Lookbook.objects.filter(slug=slug).exists():
            self.stdout.write(f"= лукбук {slug}")
            return
        lb = Lookbook(slug=slug, title=title, season=season, is_premium=premium, description=description, status=status)
        lb.cover.save(f"{slug}.jpg", make_cover(index, f"LOOK {index + 1:02d}"), save=False)
        lb.save()
        for pos, (item_title, shop, price) in enumerate(items):
            item = LookItem(lookbook=lb, position=pos, title=item_title, shop=shop, price=price, url=SHOPS[shop])
            item.image.save(f"{slug}-{pos}.jpg", make_item(pos + index, shop), save=False)
            item.clicks_count = random.randint(0, 140) if status == Lookbook.Status.APPROVED else 0
            item.save()
        self.stdout.write(f"+ лукбук {slug} ({len(items)} вещей)")

    def _users(self):
        password = os.environ.get("DEMO_PASSWORD")  # .env уже прочитан в settings.py
        if not password:
            raise CommandError("Задайте DEMO_PASSWORD в .env, чтобы создать тестовых пользователей.")
        User = get_user_model()

        editor, created = User.objects.get_or_create(email="editor@demo.local", defaults={"is_staff": True})
        if created:
            editor.set_password(password)
            editor.save()
        editor.groups.add(Group.objects.get(name=EDITOR_GROUP))

        member, created = User.objects.get_or_create(email="member@demo.local")
        if created:
            member.set_password(password)
            member.save()
        if not Order.objects.filter(user=member, status=Order.Status.PAID).exists():
            order = Order.objects.create(
                user=member, product=Product.objects.get(slug="season"),
                stripe_checkout_session_id=f"demo_{uuid.uuid4().hex}",
            )
            order.mark_paid(amount_total=2900, currency="eur")
        self.stdout.write("+ editor@demo.local (редактор), member@demo.local (оплаченный сезон)")
