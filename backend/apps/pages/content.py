"""
What the site sells and what it says about the stylist: names, texts and prices, in three languages.

`manage.py load_content` writes this into the database; `seed_demo` uses the same texts. After that
everything can be edited in the admin (Billing > Plans, Pages > Stylist profile).

Clients' words and photos never go into this file or the repository: they are added in the admin.
"""
from apps.billing.models import Product

LANGS = ("en", "ru", "uk")
K = Product.Kind


def tr(en, ru, uk):
    return dict(zip(LANGS, (en, ru, uk)))


def lines(*rows):
    """Turns (en, ru, uk) rows into three multi-line texts."""
    return tr(*("\n".join(row[i] for row in rows) for i in range(3)))


def translated(prefix, values):
    return {f"{prefix}_{code}": value for code, value in values.items()}


def fields(data):
    """{"name": tr(…), "price": 9} -> {"name_en": …, "name_ru": …, "name_uk": …, "price": 9}"""
    result = {}
    for key, value in data.items():
        result.update(translated(key, value) if isinstance(value, dict) else {key: value})
    return result


PRODUCTS = [
    # The subscription: opens the closed Telegram channel
    dict(
        slug="smart", kind=K.SUBSCRIPTION, price=15, position=1, is_featured=True,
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
    # The main personal service: the dark card next to the one-off services
    dict(
        slug="image-strategy", kind=K.PERSONAL, price=379, position=3,
        name=tr("IMAGE STRATEGY", "IMAGE STRATEGY", "IMAGE STRATEGY"),
        tagline=tr(
            "A full image strategy: the impression you make and how to steer it",
            "Полная имиджевая стратегия: какое впечатление вы производите и как им управлять",
            "Повна іміджева стратегія: яке враження ви справляєте і як ним керувати",
        ),
        features=lines(
            ("An in-depth questionnaire and style tests", "Расширенная анкета и стилистические тесты", "Розширена анкета і стилістичні тести"),
            ("Your style type, leading and secondary archetypes",
             "Психотип, ведущие и дополнительные архетипы",
             "Психотип, провідні та додаткові архетипи"),
            ("A review of your appearance and current image", "Разбор внешности и текущего имиджа", "Розбір зовнішності та поточного іміджу"),
            ("An image concept built on your goals", "Имиджевая концепция под ваши цели", "Іміджева концепція під ваші цілі"),
            ("Advice on palette, silhouettes, textures, hair and make-up",
             "Советы по палитре, силуэтам, фактурам, причёске и макияжу",
             "Поради щодо палітри, силуетів, фактур, зачіски та макіяжу"),
            ("Your own Image Book and how to put the strategy into practice",
             "Личный Image Book и советы, как воплотить стратегию",
             "Особистий Image Book і поради, як втілити стратегію"),
        ),
    ),
    # One-off services
    dict(
        slug="visual-dna", kind=K.SERVICE, price=189, position=10,
        name=tr("VISUAL DNA", "VISUAL DNA", "VISUAL DNA"),
        tagline=tr(
            "Your personal style code: palette, silhouettes, textures, a moodboard and your own PDF guide",
            "Индивидуальный код стиля: палитра, силуэты, фактуры, мудборд и личный PDF-гайд",
            "Індивідуальний код стилю: палітра, силуети, фактури, мудборд і особистий PDF-гайд",
        ),
        features=lines(
            ("A questionnaire before we start", "Анкета до начала работы", "Анкета до початку роботи"),
            ("A review of your appearance, character and taste",
             "Разбор внешности, характера и вкусов",
             "Розбір зовнішності, характеру та смаків"),
            ("Your leading archetypes, style type and style DNA",
             "Ведущие архетипы, психотип и ваша стилевая ДНК",
             "Провідні архетипи, психотип і ваша стильова ДНК"),
            ("A personal colour palette", "Личная цветовая палитра", "Особиста колірна палітра"),
            ("Lines, silhouettes, textures, prints and accessories",
             "Линии, силуэты, фактуры, принты и аксессуары",
             "Лінії, силуети, фактури, принти та аксесуари"),
            ("A moodboard and a personal PDF guide", "Мудборд и персональный PDF-гайд", "Мудборд і персональний PDF-гайд"),
        ),
    ),
    dict(
        slug="wardrobe-audit", kind=K.SERVICE, price=199, position=11,
        name=tr("WARDROBE AUDIT", "WARDROBE AUDIT", "WARDROBE AUDIT"),
        tagline=tr(
            "An online wardrobe review: what to keep, what to let go, new outfits and a shopping list",
            "Онлайн-разбор гардероба: что оставить, что убрать, новые сочетания и список покупок",
            "Онлайн-розбір гардероба: що залишити, що прибрати, нові поєднання і список покупок",
        ),
        features=lines(
            ("A review of your clothes from photos and on a video call",
             "Разбор вещей по фото и видеосвязи",
             "Розбір речей за фото та відеозв'язком"),
            ("Fit, proportions, colour and relevance", "Посадка, пропорции, цвет и актуальность", "Посадка, пропорції, колір і актуальність"),
            ("The pieces that no longer work for your image",
             "Вещи, которые больше не работают на ваш имидж",
             "Речі, які більше не працюють на ваш імідж"),
            ("New outfits from what you already have", "Новые сочетания из того, что уже есть", "Нові поєднання з того, що вже є"),
            ("What is missing: a personal shopping list",
             "Чего не хватает: персональный Shopping List",
             "Чого бракує: персональний Shopping List"),
            ("Advice on building the wardrobe further",
             "Советы, как развивать гардероб дальше",
             "Поради, як розвивати гардероб далі"),
        ),
    ),
    dict(
        slug="personal-shopping", kind=K.SERVICE, price=299, position=12,
        name=tr("PERSONAL SHOPPING", "PERSONAL SHOPPING", "PERSONAL SHOPPING"),
        tagline=tr(
            "Online shopping for your style and budget: ready outfits and a link to every piece",
            "Онлайн-шопинг под ваш стиль и бюджет: готовые образы и ссылка на каждую вещь",
            "Онлайн-шопінг під ваш стиль і бюджет: готові образи та посилання на кожну річ",
        ),
        features=lines(
            ("Your goals, needs and budget", "Цели, потребности и бюджет", "Цілі, потреби та бюджет"),
            ("Brands and online shops that suit you", "Подходящие бренды и интернет-магазины", "Бренди та інтернет-магазини, що вам пасують"),
            ("Clothes, shoes and accessories in your style",
             "Одежда, обувь и аксессуары под ваш стиль",
             "Одяг, взуття та аксесуари під ваш стиль"),
            ("Ready outfits and visual collages", "Готовые сочетания и визуальные коллажи", "Готові поєднання та візуальні колажі"),
            ("Active links to buy", "Активные ссылки для покупки", "Активні посилання для покупки"),
            ("How to wear the new pieces with your own wardrobe",
             "Как сочетать покупки с вашим гардеробом",
             "Як поєднувати покупки з вашим гардеробом"),
        ),
    ),
    dict(
        slug="special-occasion", kind=K.SERVICE, price=99, position=13,
        name=tr("SPECIAL OCCASION", "SPECIAL OCCASION", "SPECIAL OCCASION"),
        tagline=tr(
            "A look for an important event: clothes, shoes, accessories and advice on hair and make-up",
            "Образ для важного события: одежда, обувь, аксессуары и советы по причёске и макияжу",
            "Образ для важливої події: одяг, взуття, аксесуари та поради щодо зачіски й макіяжу",
        ),
        features=lines(
            ("The event's format and dress code", "Формат события и дресс-код", "Формат події та дрес-код"),
            ("The concept of the look", "Стилистическая концепция образа", "Стилістична концепція образу"),
            ("Clothes, shoes and accessories", "Одежда, обувь и аксессуары", "Одяг, взуття та аксесуари"),
            ("Visual collages", "Визуальные коллажи", "Візуальні колажі"),
            ("Advice on hair and make-up", "Советы по причёске и макияжу", "Поради щодо зачіски та макіяжу"),
            ("Links to the pieces you need", "Ссылки на нужные вещи", "Посилання на потрібні речі"),
        ),
    ),
    # The stylist's test STYLE DNA 2027 (apps/quiz)
    dict(
        slug="style-dna-test", kind=K.DIGITAL, price=19, position=20, opens_style_test=True,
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
    # Waits for the stylist's questions, shown as "Coming soon"
    dict(
        slug="archetype-code", kind=K.DIGITAL, price=19, coming_soon=True, position=21,
        name=tr("Style archetypes test", "Тест на архетипы стиля", "Тест на архетипи стилю"),
        tagline=tr(
            "Shows which style archetypes lead in you",
            "Покажет, какие стилевые архетипы в вас ведущие",
            "Покаже, які стильові архетипи у вас провідні",
        ),
    ),
]

# No longer sold. `load_content` hides them and deletes nothing: old orders point to them
RETIRED = [
    "personal", "piece-check", "event-outfit", "wardrobe-review", "online-consultation", "season-capsule", "gift-certificate",
    "style-test", "appearance-type", "smart-wardrobe", "seasonal-code", "style-dna",
]

# Demo looks that are no longer needed: `load_content` takes them off the site (status "draft")
RETIRED_LOOKS = ["wardrobe-basics", "winter-layers", "summer-linen"]

PROFILE = dict(
    name=tr("Anna Tumanyan", "Анна Туманян", "Анна Туманян"),
    instagram_url="https://www.instagram.com/anna_fashionstyle_/",
    tiktok_url="https://www.tiktok.com/@anna_m___",
    # The first paragraph is shown as a quote
    about=tr(
        "Style is the language you speak to the world without saying a word. "
        "My job is to make it expressive and entirely yours.\n\n"
        "I'm a stylist and image maker, the founder of FASHION CODE, with 12 years in fashion. I bring together "
        "the psychology of style, archetypes and fashion history, so that your look shows your character "
        "and makes the impression you want.",
        "Стиль — это язык, на котором вы говорите с миром, не произнося ни слова. "
        "Моя задача — сделать его выразительным и исключительно вашим.\n\n"
        "Я стилист-имиджмейкер и основательница FASHION CODE, 12 лет в моде. Соединяю психологию стиля, архетипы "
        "и историю моды, чтобы образ раскрывал ваш характер и производил нужное впечатление.",
        "Стиль — це мова, якою ви говорите зі світом, не промовляючи ні слова. "
        "Моє завдання — зробити її виразною і винятково вашою.\n\n"
        "Я стиліст-іміджмейкер і засновниця FASHION CODE, 12 років у моді. Поєдную психологію стилю, архетипи "
        "та історію моди, щоб образ розкривав ваш характер і справляв потрібне враження.",
    ),
    points=lines(
        ("12 years in the fashion industry", "12 лет в индустрии моды", "12 років в індустрії моди"),
        ("Shoots with celebrities and public figures",
         "Съёмки со звёздами и публичными личностями",
         "Зйомки із зірками та публічними особистостями"),
        ("Fashion shows and presentations of designer collections",
         "Модные показы и презентации дизайнерских коллекций",
         "Модні покази та презентації дизайнерських колекцій"),
        ("Corporate style, window displays and merchandising for brands",
         "Корпоративный стиль, витрины и развеска коллекций для брендов",
         "Корпоративний стиль, вітрини та мерчандайзинг для брендів"),
        ("Lectures on fashion history and styling",
         "Авторские лекции по истории моды и стилистике",
         "Авторські лекції з історії моди та стилістики"),
    ),
)

# Files in backend/media/ (outside Git): `load_content` takes them if the profile has no photo yet
PHOTOS = {"photo": "profile/hero.jpg", "about_photo": "profile/about.jpg"}
# Client screenshots from this folder become reviews on the home page, in the order of their names
REVIEWS = "screens/reviews"
