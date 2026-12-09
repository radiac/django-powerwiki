"""
A user or key has at most one permission entry per wiki
"""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import ApiKey, Wiki, WikiApiPermission, WikiUserPermission


User = get_user_model()


@pytest.fixture
def wiki(db):
    return baker.make(Wiki, slug_part="slug", perm_read=constants.PERM_PUBLIC)


@pytest.fixture
def user(db):
    return baker.make(User)


def test_user_permission__duplicate__rejected(wiki, user):
    baker.make(WikiUserPermission, wiki=wiki, user=user)
    with pytest.raises(IntegrityError), transaction.atomic():
        baker.make(WikiUserPermission, wiki=wiki, user=user)


def test_user_permission__other_wiki_or_user__allowed(wiki, user):
    other_wiki = baker.make(Wiki, slug_part="other")
    other_user = baker.make(User)
    baker.make(WikiUserPermission, wiki=wiki, user=user)
    baker.make(WikiUserPermission, wiki=other_wiki, user=user)
    baker.make(WikiUserPermission, wiki=wiki, user=other_user)
    assert WikiUserPermission.objects.count() == 3


def test_api_permission__duplicate__rejected(wiki, user):
    key = baker.make(ApiKey, user=user)
    baker.make(WikiApiPermission, api_key=key, wiki=wiki)
    with pytest.raises(IntegrityError), transaction.atomic():
        baker.make(WikiApiPermission, api_key=key, wiki=wiki)


def test_settings_form__same_user_twice__error_not_crash(client, wiki, user):
    admin = baker.make(User, is_staff=True, is_superuser=True)
    client.force_login(admin)
    data = {
        "title": wiki.title,
        "slug": wiki.slug,
        "description": "",
        "perm_read": wiki.perm_read,
        "perm_edit": wiki.perm_edit,
        "perm_manage": wiki.perm_manage,
        "markup_engine": wiki.markup_engine,
        "user_permissions-TOTAL_FORMS": 2,
        "user_permissions-INITIAL_FORMS": 0,
        "user_permissions-MIN_NUM_FORMS": 0,
        "user_permissions-MAX_NUM_FORMS": 1000,
        "user_permissions-0-user": user.pk,
        "user_permissions-1-user": user.pk,
        "user_permissions-1-can_edit": "on",
    }
    response = client.post(reverse("powerwiki:wiki-settings", args=[wiki.slug]), data)
    assert response.status_code == 200
    assert WikiUserPermission.objects.count() == 0
