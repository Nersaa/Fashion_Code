"""
Demo content for development: the subscription, services and digital products from the
concept, looks with placeholder images in three languages, the stylist profile, sample
screenshots and, with a flag, two test users. Safe to run repeatedly: nothing is duplicated.

    python manage.py seed_demo            # products, looks, profile, screenshots
    python manage.py seed_demo --users    # + editor@demo.local and member@demo.local
                                          #   (password comes from DEMO_PASSWORD in .env)
    python manage.py seed_demo --reset    # delete the demo content above, then recreate it

Prices are placeholders: the concept does not fix them yet. Change them in the admin.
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
from apps.pages.models import Profile, Screenshot

LANGS = ("en", "ru", "uk")
K = Product.Kind
T = Lookbook.Tier


def tr(en, ru, uk):
    return dict(zip(LANGS, (en, ru, uk)))


def lines(*rows):
    """Turns (en, ru, uk) rows into three multi-line texts."""
    return tr(*("\n".join(row[i] for row in rows) for i in range(3)))


PRODUCTS = [
    # The subscription: opens the closed Telegram channel
    dict(
        slug="smart", kind=K.SUBSCRIPTION, price=9, position=1, is_featured=True,
        name=tr("Smart", "Smart", "Smart"),
        price_note=tr("per month", "в месяц", "на місяць"),
        tagline=tr(
            "Mass-market and Ukrainian brands, new looks every week",
            "Масс-маркет и украинские бренды, новые луки каждую неделю",
            "Мас-маркет і українські бренди, нові луки щотижня",
        ),
        features=lines(
            ("Looks of the week: Zara, Mango, H&M, Reserved", "Луки недели: Zara, Mango, H&M, Reserved", "Луки тижня: Zara, Mango, H&M, Reserved"),
            ("Ukrainian brands", "Украинские бренды", "Українські бренди"),
            ("Sale edits and Black Friday", "Подборки распродаж и Black Friday", "Добірки розпродажів і Black Friday"),
            ("A link to every piece", "Ссылка на каждую вещь", "Посилання на кожну річ"),
            ("Promo codes for Ukrainian brands", "Промокоды украинских брендов", "Промокоди українських брендів"),
            ("Outfits for an occasion", "Образы на повод", "Образи на привід"),
            ("Luxury edit: premium pieces and their affordable versions",
             "Luxury edit: премиум-вещи и их доступные версии",
             "Luxury edit: преміум-речі та їхні доступні версії"),
        ),
    ),
    # Personal work
    dict(
        slug="personal", kind=K.PERSONAL, price=250, price_from=True, position=3,
        name=tr("Personal", "Personal", "Personal"),
        tagline=tr(
            "Full wardrobe styling, from the test to shopping together",
            "Полное ведение гардероба: от теста до совместного шопинга",
            "Повний супровід гардероба: від тесту до спільного шопінгу",
        ),
        features=lines(
            ("Questionnaire and style test", "Анкета и тест стиля", "Анкета і тест стилю"),
            ("Wardrobe review", "Разбор гардероба", "Розбір гардероба"),
            ("A call or a meeting", "Созвон или встреча", "Дзвінок або зустріч"),
            ("Capsule and shopping list", "Капсула и список покупок", "Капсула і список покупок"),
            ("Shopping online or in person", "Шопинг онлайн или вживую", "Шопінг онлайн або наживо"),
            ("Chat support afterwards", "Поддержка в чате после", "Підтримка в чаті після"),
        ),
    ),
    # One-off services
    dict(
        slug="piece-check", kind=K.SERVICE, price=15, position=10,
        name=tr("Piece or outfit check", "Оценка вещи или лука", "Оцінка речі або луку"),
        tagline=tr(
            "Send a photo or a link and get an answer: buy it or not, and what to wear it with",
            "Присылаете фото или ссылку, получаете ответ: брать или нет и с чем носить",
            "Надсилаєте фото або посилання, отримуєте відповідь: брати чи ні і з чим носити",
        ),
    ),
    dict(
        slug="event-outfit", kind=K.SERVICE, price=35, position=11,
        name=tr("Outfit for an event", "Образ на событие", "Образ на подію"),
        tagline=tr(
            "A wedding, an interview, a photo shoot: 2–3 ready outfits with links",
            "Свадьба, собеседование, фотосессия: 2–3 готовых образа со ссылками",
            "Весілля, співбесіда, фотосесія: 2–3 готові образи з посиланнями",
        ),
    ),
    dict(
        slug="wardrobe-review", kind=K.SERVICE, price=60, position=12,
        name=tr("Wardrobe review from photos", "Разбор гардероба по фото", "Розбір гардероба за фото"),
        tagline=tr(
            "What to keep, what to let go and what to add",
            "Что оставить, что убрать, что докупить",
            "Що залишити, що прибрати, що докупити",
        ),
    ),
    dict(
        slug="online-consultation", kind=K.SERVICE, price=45, position=13,
        name=tr("Online consultation", "Онлайн-консультация", "Онлайн-консультація"),
        price_note=tr("60 min", "60 минут", "60 хвилин"),
        tagline=tr(
            "A call: your style, your type, answers to your questions",
            "Созвон: стиль, типаж, ответы на вопросы",
            "Дзвінок: стиль, типаж, відповіді на питання",
        ),
    ),
    dict(
        slug="season-capsule", kind=K.SERVICE, price=90, position=14,
        name=tr("Capsule for the season", "Капсула на сезон", "Капсула на сезон"),
        tagline=tr(
            "10–15 pieces that make 20+ outfits",
            "10–15 вещей, из которых собирается 20+ образов",
            "10–15 речей, з яких складається 20+ образів",
        ),
    ),
    dict(
        slug="gift-certificate", kind=K.SERVICE, price=15, price_from=True, position=15,
        name=tr("Gift certificate", "Подарочный сертификат", "Подарунковий сертифікат"),
        tagline=tr(
            "A subscription or any service as a gift",
            "Подписка или любая услуга в подарок",
            "Підписка або будь-яка послуга в подарунок",
        ),
    ),
    # Digital products: not built yet, shown as "Coming soon"
    dict(
        slug="style-test", kind=K.DIGITAL, price=0, coming_soon=True, position=20,
        name=tr("Free style test", "Бесплатный тест стиля", "Безкоштовний тест стилю"),
        tagline=tr("5–7 questions and a short result", "5–7 вопросов и короткий результат", "5–7 питань і короткий результат"),
    ),
    dict(
        slug="archetype-code", kind=K.DIGITAL, price=29, coming_soon=True, position=21,
        name=tr("ARCHETYPE CODE", "ARCHETYPE CODE", "ARCHETYPE CODE"),
        tagline=tr(
            "A full archetype breakdown: video, guide, recommendations",
            "Полный разбор архетипа: видео, гайд, рекомендации",
            "Повний розбір архетипу: відео, гайд, рекомендації",
        ),
    ),
    # The stylist's test STYLE DNA 2027 (apps/quiz). To sell it: set the price and untick "coming soon"
    dict(
        slug="style-dna-test", kind=K.DIGITAL, price=19, coming_soon=True, position=22, opens_style_test=True,
        name=tr("STYLE DNA 2027 test", "Тест STYLE DNA 2027", "Тест STYLE DNA 2027"),
        tagline=tr(
            "20 questions and your style type: visual code, what to try, looks that suit it",
            "20 вопросов и ваш психотип: визуальный код, что попробовать, подходящие образы",
            "20 запитань і ваш психотип: візуальний код, що спробувати, образи, які пасують",
        ),
        features=lines(
            ("20 questions, 10–15 minutes, you can stop and come back",
             "20 вопросов, 10–15 минут, можно прерваться и вернуться",
             "20 запитань, 10–15 хвилин, можна перерватися і повернутися"),
            ("One of 5 types, a mix of two or several at once",
             "Один из 5 психотипов, сочетание двух или сразу несколько",
             "Один із 5 психотипів, поєднання двох або одразу кілька"),
            ("Your visual code: lines, fabrics, accessories",
             "Ваш визуальный код: линии, ткани, аксессуары",
             "Ваш візуальний код: лінії, тканини, аксесуари"),
            ("The result stays in your account", "Результат остаётся в кабинете", "Результат залишається в кабінеті"),
            ("One purchase is one test", "Одна покупка — одно прохождение", "Одна покупка — одне проходження"),
        ),
    ),
    dict(
        slug="appearance-type", kind=K.DIGITAL, price=19, coming_soon=True, position=23,
        name=tr("Appearance type test", "Тест на типаж внешности", "Тест на типаж зовнішності"),
        tagline=tr(
            "Your type, the cuts and colours that suit it",
            "Разбор типажа, подходящие фасоны и цвета",
            "Розбір типажу, фасони та кольори, що пасують",
        ),
    ),
    dict(
        slug="smart-wardrobe", kind=K.DIGITAL, price=39, coming_soon=True, position=24,
        name=tr("SMART WARDROBE", "SMART WARDROBE", "SMART WARDROBE"),
        tagline=tr(
            "A capsule wardrobe for your archetype and a shopping checklist",
            "Капсульный гардероб под архетип, чек-лист покупок",
            "Капсульний гардероб під архетип, чек-лист покупок",
        ),
    ),
    dict(
        slug="seasonal-code", kind=K.DIGITAL, price=25, coming_soon=True, position=25,
        name=tr("SEASONAL FASHION CODE", "SEASONAL FASHION CODE", "SEASONAL FASHION CODE"),
        tagline=tr(
            "A seasonal guide built on your results",
            "Сезонный гид под ваши результаты",
            "Сезонний гід під ваші результати",
        ),
    ),
    dict(
        slug="style-dna", kind=K.DIGITAL, price=59, coming_soon=True, position=26,
        name=tr("STYLE DNA PASSPORT", "STYLE DNA PASSPORT", "STYLE DNA PASSPORT"),
        tagline=tr(
            "All your results in one personal style passport",
            "Все результаты в одном персональном паспорте стиля",
            "Усі результати в одному персональному паспорті стилю",
        ),
    ),
]

# Which style types the demo looks suit: they show up under the test's result
STYLE_TYPES = {
    "wardrobe-basics": "natural,classic",
    "office-not-boring": "dramatic,classic",
    "weekend-in-the-city": "gamine,natural",
    "winter-layers": "gamine,natural",
    "date-night": "romantic,dramatic",
    "summer-linen": "romantic,natural",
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
    ("wardrobe-basics", T.FREE, "all",
     tr("Basics: where a wardrobe starts", "База: с чего начинается гардероб", "База: з чого починається гардероб"),
     tr("Five pieces that everything else is built around.",
        "Пять вещей, вокруг которых собирается всё остальное.",
        "П'ять речей, навколо яких збирається все інше."),
     [piece("White shirt", "Белая рубашка", "Біла сорочка", "COS", 59),
      piece("Trench coat", "Тренч", "Тренч", "Mango", 99),
      piece("Straight trousers", "Прямые брюки", "Прямі штани", "Zara", 45),
      piece("Loafers", "Лоферы", "Лофери", "Reserved", 59),
      piece("Heavy cotton tee", "Плотная футболка", "Щільна футболка", "Uniqlo", 15)]),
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
    ("winter-layers", T.FREE, "winter",
     tr("Winter layers without the bulk", "Зимние слои без объёма", "Зимові шари без об'єму"),
     tr("Warm, and you still look like yourself, not five layers of clothing.",
        "Тепло, и при этом вы выглядите собой, а не пятью слоями одежды.",
        "Тепло, і при цьому ви виглядаєте собою, а не п'ятьма шарами одягу."),
     [piece("Wool coat", "Шерстяное пальто", "Вовняне пальто", "Mango", 149),
      piece("Fine-knit turtleneck", "Тонкая водолазка", "Тонка водолазка", "Uniqlo", 25),
      piece("Knit midi skirt", "Вязаная юбка миди", "В'язана спідниця міді", "Zara", 45),
      piece("Tall boots", "Высокие сапоги", "Високі чоботи", "Reserved", 79),
      piece("Chunky scarf", "Объёмный шарф", "Об'ємний шарф", "H&M", 25)]),
    ("date-night", T.FREE, "all",
     tr("Date night", "Образ на свидание", "Образ на побачення"),
     tr("A look for an evening out that feels easy to wear.",
        "Образ на вечер, в котором легко и свободно.",
        "Образ на вечір, у якому легко й вільно."),
     [piece("Satin slip skirt", "Атласная юбка-комбинация", "Атласна спідниця-комбінація", "Zara", 39),
      piece("Fine knit cardigan", "Тонкий кардиган", "Тонкий кардиган", "Mango", 45),
      piece("Slingback heels", "Слингбэки", "Слінгбеки", "Reserved", 49),
      piece("Small shoulder bag", "Маленькая сумка на плечо", "Маленька сумка на плече", "H&M", 29)]),
    ("summer-linen", T.FREE, "summer",
     tr("Summer linen", "Летний лён", "Літній льон"),
     tr("Linen and cotton for the heat, without looking crumpled.",
        "Лён и хлопок для жары, без помятого вида.",
        "Льон і бавовна для спеки, без пом'ятого вигляду."),
     [piece("Linen shirt", "Льняная рубашка", "Лляна сорочка", "H&M", 29),
      piece("Linen trousers", "Льняные брюки", "Лляні штани", "Mango", 49),
      piece("Leather sandals", "Кожаные сандалии", "Шкіряні сандалі", "Zara", 49),
      piece("Straw bag", "Соломенная сумка", "Солом'яна сумка", "Reserved", 35)]),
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

PROFILE = dict(
    name=tr("Anna", "Анна", "Анна"),
    instagram_url="https://www.instagram.com/anna_fashionstyle_/",
    about=tr(
        "Fashion is a way to show who you are. I help you find clothes that feel like you, not like the season's trends.\n\n"
        "Here I put together looks with links to every piece, from the mass market and Ukrainian brands to premium ones, "
        "and I work with clients one to one.",
        "Мода — это способ показать, кто ты. Я помогаю найти одежду, в которой вы чувствуете себя собой, а не трендами сезона.\n\n"
        "Здесь я собираю луки со ссылками на каждую вещь, от масс-маркета и украинских брендов до премиума, "
        "и работаю с клиентами лично.",
        "Мода — це спосіб показати, хто ти. Я допомагаю знайти одяг, у якому ви почуваєтеся собою, а не трендами сезону.\n\n"
        "Тут я збираю луки з посиланнями на кожну річ, від мас-маркету та українських брендів до преміуму, "
        "і працюю з клієнтами особисто.",
    ),
    points=lines(
        ("A link to every piece in every look", "Ссылка на каждую вещь в каждом луке", "Посилання на кожну річ у кожному луці"),
        ("Mass-market, Ukrainian and premium brands", "Масс-маркет, украинские и премиум-бренды", "Мас-маркет, українські та преміум-бренди"),
        ("Style built around you, not around trends", "Стиль вокруг вас, а не вокруг трендов", "Стиль навколо вас, а не навколо трендів"),
    ),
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


def _translated(prefix, values):
    return {f"{prefix}_{code}": value for code, value in values.items()}


def _fields(data):
    fields = {}
    for key, value in data.items():
        fields.update(_translated(key, value) if isinstance(value, dict) else {key: value})
    return fields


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
            _, created = Product.objects.get_or_create(slug=slug, defaults=_fields(data))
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
            **_translated("title", title), **_translated("description", description),
        )
        lb.cover.save(f"{slug}.jpg", make_cover(index, f"Look {index + 1:02d}"), save=False)
        lb.save()
        for pos, (item_title, shop, price) in enumerate(items):
            item = LookItem(
                lookbook=lb, position=pos, shop=shop, price=price, url=SHOPS.get(shop, UA_SHOP_URL),
                **_translated("title", item_title),
            )
            item.image.save(f"{slug}-{pos}.jpg", make_item(pos + index, shop), save=False)
            item.clicks_count = random.randint(0, 140) if status == Lookbook.Status.APPROVED else 0
            item.save()
        self.stdout.write(f"+ look {slug} ({tier}, {len(items)} pieces)")

    def _profile(self):
        if Profile.objects.exists():
            self.stdout.write("= stylist profile")
            return
        Profile(**_fields(PROFILE)).save()
        self.stdout.write("+ stylist profile (no photos yet)")

    def _screenshots(self):
        if Screenshot.objects.exists():
            self.stdout.write("= screenshots")
            return
        for i, caption in enumerate(POSTS):
            shot = Screenshot(kind=Screenshot.Kind.POST, position=i, **_translated("caption", caption))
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
