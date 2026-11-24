from django.contrib import admin

from powerwiki.models import Asset, Page, Wiki, WikiUserPermission


def test_models__registered_in_admin():
    for model in (Wiki, Page, Asset):
        assert model in admin.site._registry


def test_wiki_admin__user_permission_inline():
    wiki_admin = admin.site._registry[Wiki]
    (inline,) = wiki_admin.inlines
    assert inline.model is WikiUserPermission
    assert inline.fields == ["user", "can_edit", "can_manage"]
    assert "perm_manage" in wiki_admin.list_display
