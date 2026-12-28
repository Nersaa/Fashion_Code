"""
The bot's own menu: what a member can find out in Telegram without opening the site.

  /menu (and a plain /start)  greeting and the buttons below
  /status                     "My subscription": access until when, renewal, channel, purchases;
                              a button for a new invite to the channel
  /plans                      plans and services by section; each one opens a card with a pay button
  /site                       the site's address and the stylist's social links

Paying from the bot: the card shows what is included and the terms. A member whose Telegram
is linked to a site account presses "I accept, pay", and the bot gives a link to mono's
payment page for that account, the same as the site does. Services first ask which Telegram the
stylist should write to: this one or the last one given with one press, or another one typed into
the chat. mono sends the buyer back to /telegram/paid/ (views.py), which checks the payment and
carries on in the chat. Telegram's own payments aren't used: digital goods there must be paid in
Stars, and payments would split between two providers.

Anything else a person writes gets a short hint with the same buttons: nobody reads that chat.

Screens open from the commands that `register_commands()` puts into Telegram's menu button
and from inline buttons (callback_query); a button press redraws the message it belongs to.
"""
import contextvars
import html
import logging
import math
from functools import partial

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils import formats, timezone, translation
from django.utils.translation import gettext as _

from apps.billing.access import access_until, has_premium_access
from apps.billing.forms import CONSENT_LINK, clean_contact, consent_label, consent_markup
from apps.billing.models import ContactMethod, Order, Product, Subscription
from apps.core import ratelimit
from apps.core.brand import slogan
from apps.core.frontend import frontend_url
from apps.core.i18n import LANGUAGE_CODES
from apps.pages.models import Profile

from .bot import TelegramError, bot_username, call, channel_configured
from .models import TelegramMember

log = logging.getLogger(__name__)

COMMANDS = ("menu", "status", "plans", "site")
SYMBOLS = {"EUR": "€", "USD": "$", "UAH": "₴", "PLN": "zł"}
CONTACT_WAIT = 24 * 3600  # how long the bot waits for a typed contact, in seconds
HINT_PAUSE = 5  # seconds: several messages in a row (or an album) get one hint
# What a person can send; the rest of a message's kinds are Telegram's own notes ("pinned a message")
WRITTEN = ("text", "photo", "video", "video_note", "voice", "audio", "document", "animation", "sticker", "contact", "location")

# The message whose button was pressed: screens redraw it instead of sending a new one
_pressed = contextvars.ContextVar("pressed_message", default=None)


# --- helpers -------------------------------------------------------------------------

def esc(text) -> str:
    """Escapes text for Telegram's HTML; quotes stay as they are."""
    return html.escape(str(text), quote=False)


def _send(chat_id, lines, rows=()):
    """One HTML message with inline buttons; rows are lists of button dicts. After a button
    press the pressed message is redrawn, so going through the menu doesn't fill the chat."""
    keyboard = [kept for kept in ([button for button in row if button] for row in rows) if kept]
    params = {
        "chat_id": chat_id, "text": "\n".join(line for line in lines if line is not None), "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": keyboard} if keyboard else None,
        "link_preview_options": {"is_disabled": True},
    }
    message_id = _pressed.get()
    if message_id:
        try:
            call("editMessageText", message_id=message_id, **params)
            return
        except TelegramError as exc:
            if "not modified" in str(exc):  # the same screen pressed twice
                return
            # Too old to edit, or deleted: send it as a new message
    call("sendMessage", **params)


def _consent_html(product, lang):
    """The consent with the document names as links (the bot writes HTML)."""
    text = consent_markup(product)
    parts, last = [], 0
    for match in CONSENT_LINK.finditer(text):
        url = frontend_url(match.group(1), lang=lang)
        parts += [esc(text[last:match.start()]), f'<a href="{esc(url)}">{esc(match.group(2))}</a>']
        last = match.end()
    return "".join(parts + [esc(text[last:])])


def _link(label, url):
    """A URL button. Telegram takes only public https links in buttons, so locally there is none
    and the text carries the link instead (see _site_line)."""
    return {"text": label, "url": url} if url.startswith("https://") else None


def _site_line(label, url):
    """Locally the link goes into the text (None = nothing to add)."""
    return None if url.startswith("https://") else f"{esc(label)}: {esc(url)}"


def _button(label, action):
    return {"text": label, "callback_data": action}


def _menu_row():
    return [_button("« " + _("Menu"), "menu")]


def _date(value) -> str:
    return formats.date_format(timezone.localtime(value).date(), "DATE_FORMAT")


def price_text(product) -> str:
    amount = product.price.normalize() if product.price == product.price.to_integral() else product.price
    text = f"{amount:f} {SYMBOLS.get(product.currency, product.currency)}"
    if product.price_from:
        text = _("from %(price)s") % {"price": text}
    if product.price_note:
        text += f" ({product.price_note})"
    return text


# --- screens ---------------------------------------------------------------------------

def _menu_rows(member):
    rows = [
        [_button(_("My subscription"), "status"), _button(_("Plans and services"), "plans")],
        [_button(_("Site and contacts"), "site")],
    ]
    user = member.user if member and member.is_linked else None
    if user and has_premium_access(user) and channel_configured() and not member.in_channel:
        rows.insert(0, [_button(_("Get the link to the channel"), "invite")])
    return rows


def show_menu(chat_id, member, lang):
    user = member.user if member and member.is_linked else None
    if user:
        lines = [_("Hi! What would you like to see?")]
    else:
        lines = [_(
            "Hi! I'm the bot of %(name)s. Here you can see the plans and services, pay for them and find "
            "the site. After you subscribe, I let you into the closed channel."
        ) % {"name": esc(settings.SITE_NAME)}]
    _send(chat_id, lines, _menu_rows(member))


def show_hint(chat_id, member, lang):
    """The answer to a message the bot can't read: what it can do, and whom to ask the rest."""
    lines = [esc(_("I'm a bot and can't read messages. Use the buttons below for prices, your subscription and the site."))]
    stylist = settings.TELEGRAM_STYLIST_USERNAME.lstrip("@")
    if stylist:
        lines.append(esc(_("Write to the stylist: @%(stylist)s") % {"stylist": stylist}))
    _send(chat_id, lines, _menu_rows(member))


def show_linked(chat_id, member, lang):
    """Right after a site account without a subscription linked this Telegram."""
    lines = [esc(_(
        "Your Telegram is linked to the account %(email)s. Now you can choose a plan and pay right here; "
        "after paying for the subscription I'll send you the link to the closed channel."
    ) % {"email": member.user.email})]
    _send(chat_id, lines, [[_button(_("Plans and services"), "plans")], _menu_row()])


def show_status(chat_id, member, lang):
    if not (member and member.is_linked):
        url = frontend_url("accounts", lang=lang)
        lines = [
            "<b>" + esc(_("My subscription")) + "</b>",
            esc(_(
                "This Telegram account isn't linked to an account on the site yet. Sign in on the site "
                "and press the Telegram button in your account: then your subscription shows here "
                "and you can pay right in the bot."
            )),
            _site_line(_("Your account"), url),
        ]
        _send(chat_id, lines, [[_link(_("Open my account"), url)], _menu_row()])
        return

    user = member.user
    lines = ["<b>" + esc(_("My subscription")) + "</b>", esc(_("Account: %(email)s") % {"email": user.email})]
    sub = (
        Subscription.objects.filter(user=user, status__in=Subscription.ACTIVE_STATUSES)
        .select_related("product").order_by("-current_period_end").first()
    )
    access = has_premium_access(user)
    if sub and sub.is_active:
        plan = sub.product.name if sub.product else _("Subscription")
        if sub.current_period_end is None:
            text = _("%(plan)s: active.") % {"plan": plan}
        elif sub.cancel_at_period_end:
            text = _("%(plan)s: won't renew, access until %(date)s.") % {"plan": plan, "date": _date(sub.current_period_end)}
        else:
            text = _("%(plan)s: active, renews on %(date)s.") % {"plan": plan, "date": _date(sub.current_period_end)}
    elif access:
        until = access_until(user)
        text = (_("Access to the channel is open until %(date)s.") % {"date": _date(until)}) if until \
            else _("Access to the channel is open.")
    else:
        text = _("No active subscription.")
    lines.append(esc(text))

    if access and channel_configured():
        lines.append(esc(_("You're in the channel.") if member.in_channel else _("You haven't joined the channel yet.")))

    orders = list(
        Order.objects.filter(user=user, status=Order.Status.PAID, product__kind__in=Product.SERVICE_KINDS)
        .select_related("product").order_by("-paid_at")[:5]
    )
    if orders:
        lines += ["", esc(_("Purchases:"))]
        lines += [f"• {esc(str(o.product.name))}, {_date(o.paid_at)}" for o in orders if o.paid_at]

    account = frontend_url("accounts", lang=lang)
    tariffs = frontend_url("tariffs", lang=lang)
    rows = []
    if access and channel_configured() and not member.in_channel:
        rows.append([_button(_("Get the link to the channel"), "invite")])
    if not access:
        rows.append([_link(_("Subscribe"), tariffs)])
        lines.append(_site_line(_("Subscribe"), tariffs))
    rows.append([_link(_("Payments, card, cancellation"), account)])
    lines.append(_site_line(_("Your account"), account))
    rows.append(_menu_row())
    _send(chat_id, lines, rows)


SECTIONS = {
    "channel": ((Product.Kind.SUBSCRIPTION, Product.Kind.PASS), lambda: _("Subscription: the closed channel")),
    "personal": ((Product.Kind.PERSONAL,), lambda: _("Personal styling")),
    "services": ((Product.Kind.SERVICE,), lambda: _("One-off services")),
}


def _on_sale():
    """What the bot offers: digital products are sold on the site, where they open."""
    return Product.objects.filter(is_active=True, coming_soon=False).exclude(kind=Product.Kind.DIGITAL)


def _section_of(product):
    return next((key for key, (kinds, _title) in SECTIONS.items() if product.kind in kinds), None)


def _open_section(key, items):
    """A section with one plan opens straight on its card."""
    return f"product:{items[0].slug}" if len(items) == 1 else f"section:{key}"


def show_plans(chat_id, member, lang):
    products = list(_on_sale())
    lines = ["<b>" + esc(_("Plans and services")) + "</b>", ""]
    rows = []
    for key, (kinds, title) in SECTIONS.items():
        items = [p for p in products if p.kind in kinds]
        if not items:
            continue
        lines.append("<b>" + esc(title()) + "</b>")
        lines += [f"• {esc(p.name)}: {esc(price_text(p))}" for p in items]
        lines.append("")
        rows.append([_button(title(), _open_section(key, items))])
    digital = Product.objects.filter(is_active=True, kind=Product.Kind.DIGITAL)
    if any(p.is_purchasable for p in digital):
        lines += [esc(_("Style tests are sold on the site.")), ""]
    elif digital:
        lines += [esc(_("Style tests are coming soon.")), ""]
    if rows:
        lines.append(esc(_("Choose a section to see what's included and pay right here.")))
    else:
        lines.append(esc(_("Nothing is on sale right now.")))
    tariffs = frontend_url("tariffs", lang=lang)
    lines.append(_site_line(_("Plans on the site"), tariffs))
    rows.append(_menu_row())
    _send(chat_id, lines, rows)


def show_section(chat_id, member, lang, key):
    kinds, title = SECTIONS[key]
    items = [p for p in _on_sale() if p.kind in kinds]
    lines = ["<b>" + esc(title()) + "</b>", ""]
    for product in items:
        lines.append(f"<b>{esc(product.name)}</b>: {esc(price_text(product))}")
        if product.tagline:
            lines.append(f"<i>{esc(product.tagline)}</i>")
        lines.append("")
    if not items:
        lines.append(esc(_("Nothing is on sale in this section right now.")))
    rows = [[_button(f"{p.name}, {price_text(p)}", f"product:{p.slug}")] for p in items]
    rows.append([_button("« " + _("Plans and services"), "plans"), *_menu_row()])
    _send(chat_id, lines, rows)


def _card_lines(product):
    lines = [f"<b>{esc(product.name)}</b>", esc(price_text(product))]
    if product.tagline:
        lines.append(f"<i>{esc(product.tagline)}</i>")
    features = product.features_list
    if features:
        lines += ["", esc(_("What's included:"))]
        lines += [f"• {esc(item)}" for item in features]
    return lines


def _back_rows(product):
    """Back to the section the card came from (or to all plans when that section has one plan)."""
    key = _section_of(product)
    items = [p for p in _on_sale() if key and p.kind in SECTIONS[key][0]]
    back = _button("« " + _("Back"), f"section:{key}") if len(items) > 1 else _button("« " + _("Plans and services"), "plans")
    return [[back, *_menu_row()]]


def _why_not(product, member):
    """Why this member can't pay for this plan from the bot right now (None = they can)."""
    if not (member and member.is_linked):
        return "unlinked"
    if product.kind == Product.Kind.SUBSCRIPTION and any(
        s.is_active for s in Subscription.objects.filter(user=member.user)
    ):
        return "subscribed"
    if not product.is_purchasable:
        return "unavailable"
    return None


def show_product(chat_id, member, lang, slug):
    product = _on_sale().filter(slug=slug).first()
    if product is None:
        show_plans(chat_id, member, lang)
        return
    lines = _card_lines(product)
    rows = []
    checkout = frontend_url("billing", "checkout", product.slug, lang=lang)
    reason = _why_not(product, member)
    lines.append("")
    if reason == "unlinked":
        lines.append(esc(_(
            "To pay right here, link this Telegram to your account on the site: sign in, open your account "
            "and press the Telegram button. Or pay on the site."
        )))
        lines.append(_site_line(_("Pay on the site"), checkout))
        rows.append([_link(_("Pay on the site"), checkout)])
    elif reason == "subscribed":
        lines.append(esc(_("Your subscription is already active. You can manage it in your account.")))
        rows.append([_button(_("My subscription"), "status")])
    elif reason == "unavailable":
        lines.append(esc(_("Payments for this plan aren't available yet.")))
        stylist = settings.TELEGRAM_STYLIST_USERNAME.lstrip("@")
        if stylist:
            lines.append(esc(_("Write to the stylist: @%(stylist)s") % {"stylist": stylist}))
    else:
        lines.append(_consent_html(product, lang))
        lines.append(esc(_("By pressing the button below you confirm this.")))
        accept = _("I accept, continue") if product.is_service \
            else _("I accept, pay %(price)s") % {"price": price_text(product)}
        rows.append([_button(accept, f"pay:{product.slug}")])
    rows += _back_rows(product)
    _send(chat_id, lines, rows)


def _payable(chat_id, member, lang, slug):
    """The plan this member can pay for now; otherwise shows its card, which says why not."""
    product = _on_sale().filter(slug=slug).first()
    if product is None or _why_not(product, member):
        show_product(chat_id, member, lang, slug)
        return None
    return product


def accept_terms(chat_id, member, lang, slug):
    """The buyer accepted the terms on the card. For a service the bot asks for a contact before the payment."""
    product = _payable(chat_id, member, lang, slug)
    if product is None:
        return
    if product.is_service:
        choose_contact(chat_id, member, lang, product)
    else:
        open_payment(chat_id, member, lang, product)


def _ready_contacts(member) -> dict:
    """What takes one press: this Telegram (if it has a username) and the last other one given."""
    ready = {}
    given = Order.objects.filter(user=member.user, contact_method=ContactMethod.TELEGRAM).exclude(contact="")
    if member.username:
        ready["mine"] = f"@{member.username}"
        given = given.exclude(contact__iexact=ready["mine"])
    last = given.order_by("-created_at").first()
    if last:
        ready["last"] = last.contact
    return ready


def _waiting_key(telegram_id) -> str:
    """Cache key of the service (its slug) whose buyer the bot expects to type a contact."""
    return f"telegram_contact:{telegram_id}"


def choose_contact(chat_id, member, lang, product):
    """Where should the stylist write? Only Telegram here, the buyer is already in it; the site offers WhatsApp too."""
    ready = _ready_contacts(member)
    if not ready:
        ask_contact(chat_id, member, lang, product.slug)
        return
    cache.set(_waiting_key(member.telegram_id), product.slug, CONTACT_WAIT)  # typed right away is fine too
    lines = [
        f"<b>{esc(product.name)}</b>", esc(price_text(product)), "",
        "<b>" + esc(_("How should the stylist reach you?")) + "</b>",
        esc(_("After payment the stylist writes to you to arrange the details.")),
    ]
    rows = [[_button(f"Telegram {contact}", f"{key}:{product.slug}")] for key, contact in ready.items()]
    rows.append([_button(_("Another Telegram"), f"another:{product.slug}")])
    rows.append([_button("« " + _("Back"), f"product:{product.slug}"), *_menu_row()])
    _send(chat_id, lines, rows)


def use_contact(chat_id, member, lang, slug, key):
    """One of the ready contacts was pressed."""
    product = _payable(chat_id, member, lang, slug)
    if product is None:
        return
    contact = _ready_contacts(member).get(key)
    if contact:
        open_payment(chat_id, member, lang, product, contact)
    else:  # an old button: the username was removed since
        choose_contact(chat_id, member, lang, product)


def ask_contact(chat_id, member, lang, slug, error=None):
    """Asks to type a Telegram; the next message in this chat is taken as the answer (handle_message)."""
    product = _payable(chat_id, member, lang, slug)
    if product is None:
        return
    cache.set(_waiting_key(member.telegram_id), slug, CONTACT_WAIT)
    lines = [
        *([esc(error), ""] if error else []),
        "<b>" + esc(_("How should the stylist reach you?")) + "</b>",
        # <code>: otherwise Telegram turns the example into a link to a stranger's profile
        esc(_(
            "Write your Telegram here: a username, like %(name)s, or a phone number with the country code, "
            "like %(phone)s."
        )) % {"name": "<code>@anna_style</code>", "phone": "<code>+380 67 123 45 67</code>"},
    ]
    back = "pay" if _ready_contacts(member) else "product"  # nothing to choose from: back to the card
    _send(chat_id, lines, [[_button("« " + _("Back"), f"{back}:{slug}"), *_menu_row()]])


def read_contact(chat_id, member, lang, slug, text):
    """The contact the buyer typed, checked by the same rules as on the site."""
    product = _payable(chat_id, member, lang, slug)
    if product is None:
        return
    try:
        contact = clean_contact(ContactMethod.TELEGRAM, text)
    except ValidationError as exc:
        error = {
            # The site's texts for these two point at its own form
            "phone_country": _("The number must start with + and the country code."),
            "username": _("This doesn't look like a username or a phone number."),
        }.get(exc.code, exc.message)
        ask_contact(chat_id, member, lang, slug, error)
        return
    open_payment(chat_id, member, lang, product, contact)


def open_payment(chat_id, member, lang, product, contact=""):
    """mono's payment page for the member's site account. `contact`: the Telegram given for a service."""
    from apps.billing.services import MonoError, MonoNotConfigured, create_checkout

    limit = (ratelimit.CHECKOUT_ACCOUNT, member.user_id)  # one count with the site's checkout
    wait = ratelimit.wait_seconds(limit)
    if wait:
        error = _("Too many attempts. Please try again in %(minutes)s min.") % {"minutes": math.ceil(wait / 60)}
        _send(chat_id, _card_lines(product) + ["", esc(error)], _back_rows(product))
        return
    ratelimit.hit(*limit)
    try:
        with translation.override(lang):  # the plan's name in the member's language
            url = create_checkout(
                member.user, product, source="telegram", consent=consent_label(product),
                result_url=settings.SITE_URL + "/telegram/paid/?order={order_id}",
                contact_method=ContactMethod.TELEGRAM if contact else "", contact=contact,
            )
    except MonoNotConfigured:
        error = _("Payments aren't available yet. Please try again later.")
    except MonoError:
        log.exception("mono refused a payment page for %s", product)
        error = _("Couldn't open the payment page. Please try again later.")
    else:
        lines = _card_lines(product)
        rows = [[{"text": _("Pay %(price)s") % {"price": price_text(product)}, "url": url}]]
        if contact:
            lines += ["", esc(_("The stylist will write to you: %(contact)s") % {"contact": f"Telegram {contact}"})]
            rows.append([_button(_("Change the contact"), f"pay:{product.slug}")])
        lines += ["", esc(_(
            "The payment page is ready. Pay by card on the secure monobank page; after paying you come back here."
        ))]
        _send(chat_id, lines, rows + _back_rows(product))
        return
    _send(chat_id, _card_lines(product) + ["", esc(error)], _back_rows(product))


def _bot_link():
    try:
        return f"https://t.me/{bot_username()}"
    except TelegramError:
        return None


def show_site(chat_id, member, lang):
    profile = Profile.load()
    site = frontend_url(lang=lang)
    lines = [f"<b>{esc(settings.SITE_NAME)}</b>", f"<i>{esc(slogan())}</i>", ""]
    if profile.name:
        lines += [esc(_("%(name)s, stylist and image maker") % {"name": profile.name}), ""]
    lines.append(esc(_("Site: %(url)s") % {"url": site}))
    links = [("Instagram", profile.instagram_url), ("TikTok", profile.tiktok_url), ("Telegram", profile.telegram_url)]
    lines += [f"{name}: {esc(url)}" for name, url in links if url]
    if profile.email:
        lines.append(esc(_("Email: %(email)s") % {"email": profile.email}))
    rows = [[_link(_("Open the site"), site)]]
    rows += [[_link(name, url)] for name, url in links if url]
    rows.append(_menu_row())
    _send(chat_id, lines, rows)


def send_channel_link(chat_id, member, lang):
    from .services import send_invite

    if not (member and member.is_linked and has_premium_access(member.user)):
        show_status(chat_id, member, lang)
        return
    if member.in_channel:
        _send(chat_id, [esc(_("You're already in the channel."))], [_menu_row()])
        return
    send_invite(member)


SCREENS = {
    "menu": show_menu, "status": show_status, "plans": show_plans, "site": show_site, "invite": send_channel_link,
    "linked": show_linked,
}
# Buttons that carry a value: "product:smart" opens the card of the plan with that slug
ACTIONS = {
    "section": show_section, "product": show_product, "pay": accept_terms,
    "mine": partial(use_contact, key="mine"), "last": partial(use_contact, key="last"), "another": ask_contact,
}


# --- entry points ------------------------------------------------------------------------

def _show(screen, chat_id, sender, *args):
    """Calls a screen for the person who asked, in the language of their site account or app."""
    from .services import _language

    cache.delete(_waiting_key(sender["id"]))  # they moved on: the next message isn't a contact any more
    member = TelegramMember.objects.select_related("user").filter(telegram_id=sender["id"]).first()
    username = sender.get("username") or ""
    if member and member.username != username:  # changed since linking: the stylist needs the current one
        member.username = username
        member.save(update_fields=["username"])
    lang = _language(member, sender)
    with translation.override(lang):
        screen(chat_id, member, lang, *args)


def open_screen(name, chat_id, sender, value=None):
    if value is None:
        _show(SCREENS[name], chat_id, sender)
    else:
        _show(ACTIONS[name], chat_id, sender, value)


def handle_message(message):
    """A private message that isn't a command: the contact, if the bot has just asked for one."""
    sender = message["from"]
    slug = cache.get(_waiting_key(sender["id"]))
    if not slug:
        if any(kind in message for kind in WRITTEN) and cache.add(f"telegram_hint:{sender['id']}", 1, HINT_PAUSE):
            _show(show_hint, message["chat"]["id"], sender)
        return
    card = message.get("contact")  # sent as a contact card; Telegram may leave out the plus
    text = "+" + card["phone_number"].lstrip("+") if card else message.get("text") or ""
    _show(read_contact, message["chat"]["id"], sender, slug, text)


def handle_callback(query):
    """A press on one of the menu's buttons."""
    try:
        call("answerCallbackQuery", callback_query_id=query["id"])  # stops the button's spinner
    except TelegramError:
        pass
    message = query.get("message") or {}
    chat = message.get("chat") or {}
    data = query.get("data") or ""
    name, _sep, value = data.partition(":")
    if chat.get("type") != "private":
        return
    if data in SCREENS:
        value = None
    elif not (name in ACTIONS and value and (name != "section" or value in SECTIONS)):
        return
    token = _pressed.set(message.get("message_id"))
    try:
        open_screen(name, chat["id"], query["from"], value)
    finally:
        _pressed.reset(token)


def register_commands():
    """Fills Telegram's menu button with the commands, in each language of the site."""
    for lang in LANGUAGE_CODES:
        with translation.override(lang):
            commands = [
                {"command": "menu", "description": _("Menu")},
                {"command": "status", "description": _("My subscription")},
                {"command": "plans", "description": _("Plans and services")},
                {"command": "site", "description": _("Site and contacts")},
            ]
        # The default list (no language) is the site's default language
        code = None if lang == settings.LANGUAGE_CODE else lang
        call("setMyCommands", commands=commands, language_code=code)


def register_profile():
    """The bot's name and texts in Telegram itself: the name in the chat list, the text above
    the Start button and the one in the bot's profile, in each language of the site."""
    for lang in LANGUAGE_CODES:
        with translation.override(lang):
            about = _("Personal styling, looks with a link to every piece and a closed Telegram channel.")
            description = "\n\n".join([
                f"{settings.SITE_NAME}. {slogan()}", about,
                _("Here you can see the plans and services, pay for them and get into the channel. Press Start."),
            ])
        code = None if lang == settings.LANGUAGE_CODE else lang
        call("setMyName", name=settings.SITE_NAME, language_code=code)
        call("setMyDescription", description=description, language_code=code)
        call("setMyShortDescription", short_description=about, language_code=code)
