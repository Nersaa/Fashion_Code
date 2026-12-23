"""The stylist's test STYLE DNA 2027: 20 questions and the texts of 16 results. After this they
are edited in the admin (Style test); content.json isn't read again."""
import json
from pathlib import Path

from django.db import migrations

CONTENT = Path(__file__).resolve().parent.parent / "content.json"


def _texts(field, values):
    return {f"{field}_{lang}": text for lang, text in values.items()}


def load(apps, schema_editor):
    Question, Option, Result = (apps.get_model("quiz", name) for name in ("Question", "Option", "Result"))
    data = json.loads(CONTENT.read_text("utf-8"))
    for number, item in enumerate(data["questions"], 1):
        question = Question.objects.create(position=number, section=item["section"], **_texts("text", item["text"]))
        for style_type, text in item["options"].items():
            Option.objects.create(question=question, type=style_type, **_texts("text", text))
    for key, fields in data["results"].items():
        values = {}
        for field, texts in fields.items():
            values.update(_texts(field, texts))
        Result.objects.create(key=key, **values)


class Migration(migrations.Migration):
    dependencies = [("quiz", "0001_initial")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
