"""
Data migrations for release 0.6
"""

from django.db import migrations, models
from django.db.models import Count
from django.db.models.functions import Lower

# Map pre-0.6 engine names to 0.6
ENGINE_MAP = {
    "powerwiki.markup.md.Markdown": "markdown",
    "powerwiki.markup.rest.RestructuredText": "restructuredtext",
    "powerwiki.markup.plain.PlainText": "plain",
}


def engine_paths_to_names(apps, schema_editor):
    """
    Markup engines are stored by name, not by the path to the class

    Only the built-in engines are changed; the path of a custom engine is left as it is.
    """
    for name in ("Wiki", "Page"):
        model = apps.get_model("powerwiki", name)
        for path, engine_name in ENGINE_MAP.items():
            model.objects.filter(markup_engine=path).update(markup_engine=engine_name)


def engine_names_to_paths(apps, schema_editor):
    """
    Put the built-in engines back; the migration can't know the paths of any others
    """
    for name in ("Wiki", "Page"):
        model = apps.get_model("powerwiki", name)
        for path, engine_name in ENGINE_MAP.items():
            model.objects.filter(markup_engine=engine_name).update(markup_engine=path)


def lowercase_names(apps, schema_editor):
    """
    Wiki slugs, page paths and asset names are always lower case

    If lowercasing would make two of them the same, change nothing and say which.
    """
    # (model, name field, the other field which makes it unique, if any)
    checks = [
        ("Wiki", "slug", None),
        ("Page", "path", "wiki_id"),
        ("Asset", "name", "wiki_id"),
    ]
    clashes = []
    for model_name, field, scope in checks:
        model = apps.get_model("powerwiki", model_name)
        group = ["lowered", scope] if scope else ["lowered"]
        duplicated = (
            model.objects.annotate(lowered=Lower(field))
            .values(*group)
            .annotate(count=Count("pk"))
            .filter(count__gt=1)
        )
        for row in duplicated:
            found = model.objects.annotate(lowered=Lower(field)).filter(
                **{key: row[key] for key in group}
            )
            clashes.append(
                f"{model_name} {field}: "
                + ", ".join(sorted(found.values_list(field, flat=True)))
            )
    if clashes:
        raise RuntimeError(
            "Cannot lowercase wiki slugs, page paths and asset names, because these"
            " would become the same once lower case. Rename or delete them and migrate"
            " again:\n" + "\n".join(clashes)
        )

    for model_name, field, scope in checks:
        model = apps.get_model("powerwiki", model_name)
        model.objects.exclude(**{field: Lower(field)}).update(**{field: Lower(field)})


def clean_permissions(apps, schema_editor):
    """
    A user's permission always grants read access, and there is only one per wiki

    Rows which said the user could not read are removed. If a user has more than one
    permission for a wiki, they are merged into the first, keeping the most access.
    """
    Permission = apps.get_model("powerwiki", "WikiPermissions")
    Permission.objects.filter(can_read=False).delete()

    duplicated = (
        Permission.objects.values("user_id", "wiki_id")
        .annotate(count=Count("pk"))
        .filter(count__gt=1)
    )
    for row in duplicated:
        first, *extra = Permission.objects.filter(
            user_id=row["user_id"], wiki_id=row["wiki_id"]
        ).order_by("pk")
        if any(permission.can_edit for permission in extra):
            Permission.objects.filter(pk=first.pk).update(can_edit=True)
        Permission.objects.filter(
            pk__in=[permission.pk for permission in extra]
        ).delete()


def fill_slug_part(apps, schema_editor):
    """
    Every wiki so far is a root wiki, so its slug is its own part
    """
    Wiki = apps.get_model("powerwiki", "Wiki")
    Wiki.objects.update(slug_part=models.F("slug"))


class Migration(migrations.Migration):
    dependencies = [
        ("powerwiki", "0005_v6_add_schema"),
    ]

    operations = [
        migrations.RunPython(engine_paths_to_names, engine_names_to_paths),
        migrations.RunPython(lowercase_names, migrations.RunPython.noop),
        migrations.RunPython(clean_permissions, migrations.RunPython.noop),
        migrations.RunPython(fill_slug_part, migrations.RunPython.noop),
    ]
