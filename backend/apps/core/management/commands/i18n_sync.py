"""
Translations without GNU gettext (handy on Windows).

    python manage.py i18n_sync          # extract strings -> update locale/*/django.po -> compile .mo
    python manage.py i18n_sync --check  # same, but exit with an error if anything is untranslated

Source strings are English. Translate them in locale/ru/LC_MESSAGES/django.po and
locale/uk/LC_MESSAGES/django.po, then run the command again to compile.
If GNU gettext is installed, Django's makemessages / compilemessages work on the same files.
"""
import ast
import re
from collections import OrderedDict
from pathlib import Path

import polib
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation.template import templatize

# function name -> argument layout: s = msgid, p = msgid + plural, c = context + msgid
PY_CALLS = {
    "_": "s", "gettext": "s", "gettext_lazy": "s",
    "ngettext": "p", "ngettext_lazy": "p",
    "pgettext": "c", "pgettext_lazy": "c",
    "npgettext": "cp", "npgettext_lazy": "cp",
}
TEMPLATE_CALL_RE = re.compile(r"\b(npgettext|pgettext|ngettext|gettext)\(")
# templatize() writes literals as u'...'
STRING_RE = re.compile(r"\s*u?('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")\s*(,?)", re.S)

PLURAL_FORMS = {
    "ru": "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);",
    "uk": "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);",
}
SKIP_PARTS = {"migrations", "tests.py", "__pycache__", "management"}


def _layout(kind, strings):
    """Turn call arguments into (context, msgid, plural)."""
    need = {"s": 1, "p": 2, "c": 2, "cp": 3}[kind]
    if len(strings) < need:
        return None
    if kind == "s":
        return ("", strings[0], "")
    if kind == "p":
        return ("", strings[0], strings[1])
    if kind == "c":
        return (strings[0], strings[1], "")
    return (strings[0], strings[1], strings[2])


def extract_python(path: Path):
    tree = ast.parse(path.read_text("utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        if name not in PY_CALLS:
            continue
        strings = []
        for arg in node.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                strings.append(arg.value)
            else:
                break
        found = _layout(PY_CALLS[name], strings)
        if found:
            yield found, node.lineno


def extract_template(path: Path):
    code = templatize(path.read_text("utf-8"), origin=str(path))
    for match in TEMPLATE_CALL_RE.finditer(code):
        pos, strings = match.end(), []
        while True:
            m = STRING_RE.match(code, pos)
            if not m:
                break
            strings.append(ast.literal_eval(m.group(1)))
            pos = m.end()
            if not m.group(2):
                break
        kind = {"gettext": "s", "ngettext": "p", "pgettext": "c", "npgettext": "cp"}[match.group(1)]
        found = _layout(kind, strings)
        if found:
            yield found, code.count("\n", 0, match.start()) + 1


class Command(BaseCommand):
    help = "Extract translatable strings, update .po files and compile .mo files (no gettext needed)."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="Fail if any string is untranslated")

    def handle(self, *args, **options):
        base = Path(settings.BASE_DIR)
        catalog = OrderedDict()

        for root in ("apps", "templates"):
            for path in sorted((base / root).rglob("*")):
                if any(part in SKIP_PARTS for part in path.parts) or not path.is_file():
                    continue
                if path.suffix == ".py":
                    found = extract_python(path)
                elif path.suffix in (".html", ".txt"):
                    found = extract_template(path)
                else:
                    continue
                rel = path.relative_to(base).as_posix()
                for (ctx, msgid, plural), line in found:
                    entry = catalog.setdefault((ctx, msgid), {"plural": plural, "where": []})
                    entry["where"].append((rel, str(line)))

        self.stdout.write(f"Found {len(catalog)} strings")
        missing_total = 0
        for code, _ in settings.LANGUAGES:
            if code == settings.LANGUAGE_CODE:
                continue
            missing_total += self._sync_language(base, code, catalog)

        if options["check"] and missing_total:
            raise CommandError(f"{missing_total} untranslated strings")

    def _sync_language(self, base: Path, code: str, catalog) -> int:
        po_path = base / "locale" / code / "LC_MESSAGES" / "django.po"
        po_path.parent.mkdir(parents=True, exist_ok=True)
        old = polib.pofile(str(po_path), wrapwidth=0) if po_path.exists() else polib.POFile(wrapwidth=0)
        old_entries = {(e.msgctxt or "", e.msgid): e for e in old if not e.obsolete}

        po = polib.POFile(wrapwidth=0)
        po.metadata = {
            "Project-Id-Version": settings.SITE_NAME,
            "Language": code,
            "MIME-Version": "1.0",
            "Content-Type": "text/plain; charset=UTF-8",
            "Content-Transfer-Encoding": "8bit",
            "Plural-Forms": PLURAL_FORMS.get(code, "nplurals=2; plural=(n != 1);"),
        }
        for (ctx, msgid), info in catalog.items():
            prev = old_entries.get((ctx, msgid))
            entry = polib.POEntry(msgctxt=ctx or None, msgid=msgid, occurrences=info["where"][:3])
            if info["plural"]:
                entry.msgid_plural = info["plural"]
                forms = 3 if code in PLURAL_FORMS else 2
                kept = prev.msgstr_plural if prev and prev.msgstr_plural else {}
                entry.msgstr_plural = {i: kept.get(i, "") for i in range(forms)}
            else:
                entry.msgstr = prev.msgstr if prev else ""
            if "%(" in msgid or "%s" in msgid:
                entry.flags.append("python-format")
            po.append(entry)

        po.save(str(po_path))
        po.save_as_mofile(str(po_path.with_suffix(".mo")))
        missing = [e for e in po if not e.translated()]
        style = self.style.WARNING if missing else self.style.SUCCESS
        self.stdout.write(style(f"{code}: {len(po) - len(missing)}/{len(po)} translated"))
        for e in missing[:15]:
            self.stdout.write(f"   missing: {e.msgid[:70]!r}")
        return len(missing)
