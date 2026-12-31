"""One-way upgrade. Never guess a default track on downgrade. Restore a pre-upgrade backup."""

import json

from django.db import migrations


def protect(apps, schema_editor):
    alias = schema_editor.connection.alias
    for name, plain, structured in (
        ("Note", ["text"], []),
        ("Attempt", ["prompt", "answer"], ["feedback"]),
        ("Run", [], ["current"]),
        ("Conversation", [], ["turns", "context"]),
        ("Profile", [], ["preferences"]),
    ):
        model = apps.get_model("study", name)
        columns = ["id", *plain, *structured]
        quote = schema_editor.quote_name
        query = "SELECT {} FROM {}".format(
            ", ".join(map(quote, columns)), quote(model._meta.db_table)
        )
        with schema_editor.connection.cursor() as cursor:
            last = None
            while True:
                cursor.execute(
                    query
                    + (" WHERE id > %s" if last is not None else "")
                    + " ORDER BY id LIMIT 250",
                    [last] if last is not None else [],
                )
                rows = cursor.fetchall()
                if not rows:
                    break
                for last, *values in rows:
                    obj = dict(zip(columns[1:], values))
                    for key in structured:
                        obj[key] = json.loads(obj[key])
                    if name == "Conversation":
                        obj["temporary"] = bool(obj["context"].get("temporary"))
                    model.objects.using(alias).filter(pk=last).update(**obj)


class Migration(migrations.Migration):
    dependencies = [("study", "0003_platform")]
    operations = [migrations.RunPython(protect)]
