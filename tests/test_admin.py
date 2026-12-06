from django.contrib import admin

from django_powerwiki.models import (
    ApiKey,
    Asset,
    Page,
    Wiki,
    WikiApiPermission,
    WikiUserPermission,
)


def test_models__registered_in_admin():
    for model in (Wiki, Page, Asset, ApiKey):
        assert model in admin.site._registry


def test_wiki_admin__user_permission_inline():
    wiki_admin = admin.site._registry[Wiki]
    (inline,) = wiki_admin.inlines
    assert inline.model is WikiUserPermission
    assert inline.fields == ["user", "can_edit", "can_manage"]
    assert "perm_manage" in wiki_admin.list_display


def test_api_key_admin__wiki_permission_inline():
    key_admin = admin.site._registry[ApiKey]
    (inline,) = key_admin.inlines
    assert inline.model is WikiApiPermission
    assert inline.fields == ["wiki", "can_write"]
    assert "key_hash" in key_admin.readonly_fields
