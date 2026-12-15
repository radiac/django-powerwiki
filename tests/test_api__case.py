"""
The API accepts wiki slugs and page paths in any case
"""

import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import ApiKey, Page, Wiki


User = get_user_model()


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki,
        slug_part="slug",
        perm_read=constants.PERM_PUBLIC,
        perm_edit=constants.PERM_PUBLIC,
    )


@pytest.fixture
def headers(db):
    raw, key_hash = ApiKey.generate()
    baker.make(
        ApiKey, user=baker.make(User), key_hash=key_hash, all_wikis=True, can_write=True
    )
    return {"HTTP_AUTHORIZATION": f"Bearer {raw}"}


def url(wiki_slug, path):
    return reverse("powerwiki:api-page", args=[wiki_slug, path])


def test_get_page__any_case(client, wiki, headers):
    baker.make(Page, wiki=wiki, path="guides/setup", title="Setup")
    response = client.get(url("SLUG", "Guides/Setup"), **headers)
    assert response.status_code == 200
    assert response.json()["path"] == "guides/setup"
    assert response.json()["wiki_slug"] == "slug"


def test_create_page__uppercase_path__lowercased(client, wiki, headers):
    response = client.post(
        url("slug", "Guides/Setup"),
        json.dumps({"title": "T", "content": "x"}),
        content_type="application/json",
        **headers,
    )
    assert response.status_code == 201
    assert response.json()["path"] == "guides/setup"
    assert Page.objects.get().path == "guides/setup"


def test_create_page__existing_in_other_case__400(client, wiki, headers):
    baker.make(Page, wiki=wiki, path="a")
    response = client.post(
        url("slug", "A"),
        json.dumps({"title": "T", "content": "x"}),
        content_type="application/json",
        **headers,
    )
    assert response.status_code == 400


def test_update_and_delete__any_case(client, wiki, headers):
    baker.make(Page, wiki=wiki, path="a", title="Old")
    response = client.patch(
        url("slug", "A"),
        json.dumps({"title": "New"}),
        content_type="application/json",
        **headers,
    )
    assert response.status_code == 200
    assert Page.objects.get().title == "New"
    assert client.delete(url("slug", "A"), **headers).status_code == 200
    assert not Page.objects.exists()
