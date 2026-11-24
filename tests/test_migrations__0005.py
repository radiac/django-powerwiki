"""
The v6 migration renames per-user permissions and removes can_read, without letting
rows which gave no access start granting it
"""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("powerwiki", "0004_wiki_archived_wiki_logo")]
AFTER = [("powerwiki", "0005_powerwiki_v6")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def restore_migrations(transactional_db):
    yield
    migrate(AFTER)


@pytest.mark.django_db(transaction=True)
def test_migration__unreadable_permissions_removed(restore_migrations):
    old = migrate(BEFORE)
    User = old.get_model("auth", "User")
    Wiki = old.get_model("powerwiki", "Wiki")
    Permission = old.get_model("powerwiki", "WikiPermissions")

    wiki = Wiki.objects.create(title="Wiki", slug="wiki")
    reader = User.objects.create(username="reader")
    editor = User.objects.create(username="editor")
    blocked = User.objects.create(username="blocked")
    Permission.objects.create(user=reader, wiki=wiki, can_read=True, can_edit=False)
    Permission.objects.create(user=editor, wiki=wiki, can_read=True, can_edit=True)
    # Gave the user no read access, so must not turn into a grant
    Permission.objects.create(user=blocked, wiki=wiki, can_read=False, can_edit=True)

    new = migrate(AFTER)
    NewPermission = new.get_model("powerwiki", "WikiUserPermission")
    rows = {p.user.username: p for p in NewPermission.objects.all()}

    assert set(rows) == {"reader", "editor"}
    assert rows["reader"].can_edit is False
    assert rows["editor"].can_edit is True
    assert rows["reader"].can_manage is False
    assert new.get_model("powerwiki", "Wiki").objects.get().perm_manage == 3
