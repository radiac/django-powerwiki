"""
REST API v1
"""

import json

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.api import actions
from django_powerwiki.models import ApiKey, Asset, Page, Wiki, WikiApiPermission


User = get_user_model()


@pytest.fixture
def user(db):
    return baker.make(User)


@pytest.fixture
def raw_key(user):
    raw, key_hash = ApiKey.generate()
    baker.make(ApiKey, user=user, key_hash=key_hash, all_wikis=True, can_write=True)
    return raw


@pytest.fixture
def key(user):
    return ApiKey.objects.get(user=user)


@pytest.fixture
def scoped_key(key):
    key.all_wikis = False
    key.save(update_fields=["all_wikis"])
    return key


@pytest.fixture
def wiki(db):
    """Everyone can read and edit"""
    return baker.make(
        Wiki,
        slug_part="slug",
        title="Wiki",
        perm_read=constants.PERM_PUBLIC,
        perm_edit=constants.PERM_PUBLIC,
    )


@pytest.fixture
def client(client, raw_key):
    """Client which sends the key"""
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {raw_key}"
    return client


@pytest.fixture
def other_wiki(db):
    return baker.make(
        Wiki, slug_part="other", title="Other", perm_read=constants.PERM_PUBLIC
    )


@pytest.fixture
def other_page(other_wiki):
    return baker.make(Page, wiki=other_wiki, path="elsewhere", title="Elsewhere")


@pytest.fixture
def other_asset(other_wiki):
    return baker.make(Asset, wiki=other_wiki, name="pic", _create_files=True)


def page_url(wiki, path):
    return reverse("powerwiki:api-page", args=[wiki.slug, path])


def send(client, method, url, data=None):
    return getattr(client, method)(
        url, data=json.dumps(data), content_type="application/json"
    )


# Authentication


@pytest.mark.parametrize(
    "url_name",
    ["api-wikis", "api-search"],
)
def test_auth__no_key__401(db, wiki, url_name):
    response = Client().get(reverse(f"powerwiki:{url_name}"))
    assert response.status_code == 401
    assert response.json() == {"error": "Unauthorized"}


def test_auth__page_without_key__401(db, wiki):
    response = Client().get(page_url(wiki, "page"))
    assert response.status_code == 401


def test_auth__unknown_key__401(db, wiki):
    response = Client().get(
        reverse("powerwiki:api-wikis"), HTTP_AUTHORIZATION="Bearer pwk_nope"
    )
    assert response.status_code == 401


def test_auth__not_bearer__401(client, raw_key):
    response = client.get(
        reverse("powerwiki:api-wikis"), HTTP_AUTHORIZATION=f"Token {raw_key}"
    )
    assert response.status_code == 401


def test_auth__stored_hash_is_not_a_key__401(client, key):
    """The hash isn't the key"""
    response = client.get(
        reverse("powerwiki:api-wikis"), HTTP_AUTHORIZATION=f"Bearer {key.key_hash}"
    )
    assert response.status_code == 401


def test_auth__inactive_user__401(client, user, wiki):
    user.is_active = False
    user.save()
    assert client.get(reverse("powerwiki:api-wikis")).status_code == 401


def test_auth__valid_key__updates_last_used(client, key, wiki):
    assert key.last_used_at is None
    assert client.get(reverse("powerwiki:api-wikis")).status_code == 200
    key.refresh_from_db()
    assert key.last_used_at is not None


def test_auth__does_not_need_csrf(client, wiki):
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.defaults.update(client.defaults)
    response = send(csrf_client, "post", page_url(wiki, "page"), {"title": "T"})
    assert response.status_code == 201


# Wikis


def test_wikis__lists_readable_wikis(client, wiki):
    baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    response = client.get(reverse("powerwiki:api-wikis"))
    assert response.status_code == 200
    assert [w["slug"] for w in results(response)] == ["slug"]
    assert response.json()["next"] is None


def test_wikis__lists_default_markup_engine(client, wiki):
    wiki.markup_engine = "restructuredtext"
    wiki.save()
    response = client.get(reverse("powerwiki:api-wikis"))
    assert results(response)[0]["markup_engine"] == "restructuredtext"


def test_wikis__restricted_key__lists_only_listed(client, scoped_key, wiki):
    baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    response = client.get(reverse("powerwiki:api-wikis"))
    assert [w["slug"] for w in results(response)] == ["slug"]


def test_wikis__ordered_by_title_then_slug(client, wiki):
    wiki.title = "B"
    wiki.save()
    baker.make(Wiki, slug_part="z", title="A", perm_read=constants.PERM_PUBLIC)
    baker.make(Wiki, slug_part="a", title="A", perm_read=constants.PERM_PUBLIC)
    response = client.get(reverse("powerwiki:api-wikis"))
    assert [w["slug"] for w in results(response)] == ["a", "z", "slug"]


def test_wikis__list_pages_through_everything(client, wiki, monkeypatch):
    monkeypatch.setattr(actions, "LIST_LIMIT", 2)
    for i in range(4):
        baker.make(
            Wiki, slug_part=f"w{i}", title="Same", perm_read=constants.PERM_PUBLIC
        )
    slugs = []
    response = client.get(reverse("powerwiki:api-wikis"))
    while True:
        slugs += [w["slug"] for w in results(response)]
        next_url = response.json()["next"]
        if not next_url:
            break
        assert "offset=" in next_url
        response = client.get(next_url)
    # Same titles are ordered by slug, so no wiki is skipped or repeated
    assert slugs == ["w0", "w1", "w2", "w3", "slug"]


# Pages


def test_pages__list(client, wiki):
    baker.make(Page, wiki=wiki, path="b", title="B")
    baker.make(Page, wiki=wiki, path="a/c", title="C")
    response = client.get(reverse("powerwiki:api-page-list", args=[wiki.slug]))
    assert response.status_code == 200
    data = response.json()
    assert [(p["path"], p["depth"]) for p in data["results"]] == [("a/c", 1), ("b", 0)]
    assert data["next"] is None


def list_url(wiki):
    return reverse("powerwiki:api-page-list", args=[wiki.slug])


def test_pages__list_pages_through_everything(client, wiki, monkeypatch):
    monkeypatch.setattr(actions, "LIST_LIMIT", 2)
    for i in range(5):
        baker.make(Page, wiki=wiki, path=f"p{i}")
    paths = []
    response = client.get(list_url(wiki))
    nexts = []
    while True:
        data = response.json()
        paths += [p["path"] for p in data["results"]]
        if not data["next"]:
            break
        nexts.append(data["next"])
        response = client.get(data["next"])
    assert paths == [f"p{i}" for i in range(5)]
    assert len(nexts) == 2
    assert "offset=2" in nexts[0]
    assert "limit" not in nexts[0]


def test_pages__list_exactly_one_page__no_next(client, wiki, monkeypatch):
    monkeypatch.setattr(actions, "LIST_LIMIT", 2)
    for i in range(2):
        baker.make(Page, wiki=wiki, path=f"p{i}")
    assert client.get(list_url(wiki)).json()["next"] is None


def test_pages__list_default_limit_is_1000():
    assert actions.LIST_LIMIT == 1000


@pytest.mark.parametrize("offset", ["-3", "x"])
def test_pages__list_bad_offset__starts_at_zero(client, wiki, offset):
    baker.make(Page, wiki=wiki, path="a")
    response = client.get(list_url(wiki), {"offset": offset})
    assert [p["path"] for p in response.json()["results"]] == ["a"]


def test_pages__list_unreadable_wiki__404(client):
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    response = client.get(reverse("powerwiki:api-page-list", args=[secret.slug]))
    assert response.status_code == 404


def test_pages__list_wiki_not_allowed_for_key__404(client, scoped_key, wiki):
    """The same as a wiki which doesn't exist, so a key can't be used to find wikis"""
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    response = client.get(reverse("powerwiki:api-page-list", args=[other.slug]))
    assert response.status_code == 404
    missing = client.get(reverse("powerwiki:api-page-list", args=["nowhere"]))
    assert response.json() == {"error": "Wiki 'other' not found"}
    assert missing.json() == {"error": "Wiki 'nowhere' not found"}


def test_page__get(client, wiki):
    baker.make(Page, wiki=wiki, path="a/b", title="Title", content="Content")
    response = client.get(page_url(wiki, "a/b"))
    assert response.status_code == 200
    data = response.json()
    assert data["path"] == "a/b"
    assert data["title"] == "Title"
    assert data["links"] == []
    assert data["backlinks"] == []
    assert data["markup_engine"] == "markdown"
    assert "content" not in data
    assert "html" not in data


def test_page__get__content(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="**Bold**")
    data = client.get(page_url(wiki, "page"), {"content": ""}).json()
    assert data["content"] == "**Bold**"
    assert "html" not in data


def test_page__get__html(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="**Bold**")
    data = client.get(page_url(wiki, "page"), {"html": ""}).json()
    assert data["html"] == "<p><strong>Bold</strong></p>"
    assert "content" not in data


def test_page__get__content_and_html(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="**Bold**")
    data = client.get(page_url(wiki, "page"), {"content": "", "html": ""}).json()
    assert data["content"] == "**Bold**"
    assert data["html"] == "<p><strong>Bold</strong></p>"


@pytest.mark.parametrize("value", ["0", "false", "False"])
def test_page__get__flag_off(client, wiki, value):
    baker.make(Page, wiki=wiki, path="page", content="x")
    data = client.get(page_url(wiki, "page"), {"content": value, "html": value}).json()
    assert "content" not in data
    assert "html" not in data


@pytest.mark.parametrize("value", ["", "1", "true"])
def test_page__get__flag_on(client, wiki, value):
    baker.make(Page, wiki=wiki, path="page", content="x")
    data = client.get(page_url(wiki, "page"), {"content": value, "html": value}).json()
    assert "content" in data
    assert "html" in data


def test_page__get__html_only_rendered_when_asked(client, wiki, monkeypatch):
    baker.make(Page, wiki=wiki, path="page", content="x")

    def fail(self, user):
        raise AssertionError("rendered")

    monkeypatch.setattr(Page, "render_content", fail)
    assert client.get(page_url(wiki, "page"), {"content": ""}).status_code == 200


def test_page__get__html_is_sanitised(client, wiki):
    baker.make(
        Page,
        wiki=wiki,
        path="page",
        content="<script>alert(1)</script><p onclick=x()>hi</p>",
    )
    html = client.get(page_url(wiki, "page"), {"html": ""}).json()["html"]
    assert "<script" not in html
    assert "onclick" not in html
    assert "hi" in html


def test_page__get__html_links_are_absolute(client, wiki):
    baker.make(Page, wiki=wiki, path="other")
    baker.make(
        Page,
        wiki=wiki,
        path="page",
        content="[a](wiki:other) [b](https://example.com/x/)",
    )
    html = client.get(page_url(wiki, "page"), {"html": ""}).json()["html"]
    assert 'href="http://testserver/wiki/slug/other/"' in html
    assert 'href="https://example.com/x/"' in html


def test_page__get__html_media_is_absolute(client, wiki):
    baker.make(Asset, wiki=wiki, name="pic.png", _create_files=True)
    baker.make(Page, wiki=wiki, path="page", content="![x](asset:pic.png)")
    html = client.get(page_url(wiki, "page"), {"html": ""}).json()["html"]
    assert 'src="http://testserver/' in html


def test_page__get__html_is_rendered_for_the_keys_user(client, wiki):
    """A link to a wiki the user can't read is not presented as a page"""
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=secret, path="hidden", title="Hidden")
    baker.make(Page, wiki=wiki, path="page", content="[x](wiki:secret:hidden)")
    html = client.get(page_url(wiki, "page"), {"html": ""}).json()["html"]
    assert "Hidden" not in html


def test_page__get__html_scoped_key__does_not_resolve_other_wikis(
    client, scoped_key, wiki, other_page, other_asset
):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    baker.make(
        Page,
        wiki=wiki,
        path="page",
        content="[](wiki:other:elsewhere) ![x](asset:other:pic)",
    )
    html = client.get(page_url(wiki, "page"), {"html": ""}).json()["html"]
    assert other_page.title not in html
    assert other_page.wiki.title not in html
    assert other_asset.get_media_url() not in html
    assert html.count('data-missing="True"') == 2


def test_page__get__html_all_wikis_key__resolves_other_wikis(
    client, wiki, other_page, other_asset
):
    baker.make(
        Page,
        wiki=wiki,
        path="page",
        content="[](wiki:other:elsewhere) ![x](asset:other:pic)",
    )
    html = client.get(page_url(wiki, "page"), {"html": ""}).json()["html"]
    assert f"{other_page.wiki.title} \u2192 {other_page.title}" in html
    assert other_asset.get_media_url() in html
    assert "data-missing" not in html


def test_page__get__outline_scoped_key__does_not_resolve_other_wikis(
    client, scoped_key, wiki, other_page
):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    baker.make(Page, wiki=wiki, path="page", content="# [](wiki:other:elsewhere)")
    data = client.get(page_url(wiki, "page"), {"outline": ""}).json()
    assert data["outline"] == [{"level": 1, "text": other_page.path}]


def test_page__get__html_scoped_key__queries_do_not_grow_with_links(
    client, scoped_key, wiki, other_page
):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    baker.make(Page, wiki=wiki, path="a", content="[](wiki:other:elsewhere)")
    baker.make(
        Page,
        wiki=wiki,
        path="b",
        content="[](wiki:other:elsewhere) [](wiki:other:two) [](wiki:other:three)",
    )
    client.get(page_url(wiki, "a"), {"html": ""})
    with CaptureQueriesContext(connection) as one:
        client.get(page_url(wiki, "a"), {"html": ""})
    with CaptureQueriesContext(connection) as many:
        client.get(page_url(wiki, "b"), {"html": ""})
    assert len(many) == len(one)


def test_page__get_missing__404(client, wiki):
    response = client.get(page_url(wiki, "nope"))
    assert response.status_code == 404
    assert "error" in response.json()


def test_page__get__lists_links_and_backlinks(client, wiki):
    target = baker.make(Page, wiki=wiki, path="target", title="Target")
    baker.make(
        Page, wiki=wiki, path="source", title="Source", content="[x](wiki:target)"
    )
    baker.make(Page, wiki=wiki, path="mid", title="Mid", content="[x](wiki:target)")
    mid = client.get(page_url(wiki, "mid")).json()
    assert [p["path"] for p in mid["links"]] == ["target"]
    assert mid["links"][0]["id"] == target.pk
    got = client.get(page_url(wiki, "target")).json()
    assert [p["path"] for p in got["backlinks"]] == ["mid", "source"]


def test_page__get__hides_links_to_wikis_the_user_cannot_read(client, wiki):
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=secret, path="hidden")
    baker.make(Page, wiki=wiki, path="page", content="[x](wiki:secret:hidden)")
    assert client.get(page_url(wiki, "page")).json()["links"] == []


def test_page__get__hides_links_to_wikis_the_key_cannot_read(client, scoped_key, wiki):
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    baker.make(Page, wiki=other, path="elsewhere")
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    baker.make(Page, wiki=wiki, path="page", content="[x](wiki:other:elsewhere)")
    assert client.get(page_url(wiki, "page")).json()["links"] == []


def test_page__get__outline(client, wiki):
    baker.make(
        Page, wiki=wiki, path="page", content="# One\n\n## Two\n\ntext\n\n# Three"
    )
    data = client.get(page_url(wiki, "page"), {"outline": ""}).json()
    assert data["outline"] == [
        {"level": 1, "text": "One"},
        {"level": 2, "text": "Two"},
        {"level": 1, "text": "Three"},
    ]
    assert "content" not in data
    assert "html" not in data


def test_page__get__outline_not_included_by_default(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="# One")
    assert "outline" not in client.get(page_url(wiki, "page")).json()


def test_page__outline_endpoint__gone(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="# One")
    assert client.get(page_url(wiki, "page") + "outline/").status_code == 404


# Create


def test_create__makes_page(client, wiki):
    response = send(
        client, "post", page_url(wiki, "new"), {"title": "New", "content": "Body"}
    )
    assert response.status_code == 201
    assert response.json() == {"path": "new", "title": "New"}
    page = Page.objects.get(wiki=wiki, path="new")
    assert page.content == "Body"
    assert page.markup_engine == wiki.markup_engine


def test_create__links_to_existing_page(client, wiki):
    target = baker.make(Page, wiki=wiki, path="target")
    send(
        client,
        "post",
        page_url(wiki, "new"),
        {"title": "N", "content": "[x](wiki:target)"},
    )
    assert list(target.backlinks.values_list("path", flat=True)) == ["new"]


def test_create__markup_engine(client, wiki):
    engine = "plain"
    send(
        client,
        "post",
        page_url(wiki, "new"),
        {"title": "New", "markup_engine": engine},
    )
    assert Page.objects.get(wiki=wiki, path="new").markup_engine == engine


def test_create__existing_page__400(client, wiki):
    baker.make(Page, wiki=wiki, path="page")
    response = send(client, "post", page_url(wiki, "page"), {"title": "T"})
    assert response.status_code == 400


def test_create__no_title__400(client, wiki):
    response = send(client, "post", page_url(wiki, "new"), {"content": "x"})
    assert response.status_code == 400
    assert not Page.objects.filter(path="new").exists()


def test_create__bad_markup_engine__400(client, wiki):
    response = send(
        client, "post", page_url(wiki, "new"), {"title": "T", "markup_engine": "nope"}
    )
    assert response.status_code == 400


def test_create__invalid_json__400(client, wiki):
    response = client.post(
        page_url(wiki, "new"), data="{nope", content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json() == {"error": "Invalid JSON"}


@pytest.mark.parametrize("body", [[], "text", 1, None])
def test_create__not_an_object__400(client, wiki, body):
    response = send(client, "post", page_url(wiki, "new"), body)
    assert response.status_code == 400
    assert response.json() == {"error": "Expected a JSON object"}


@pytest.mark.parametrize("field", ["title", "content", "markup_engine"])
def test_create__field_not_a_string__400(client, wiki, field):
    data = {"title": "T", field: 5}
    response = send(client, "post", page_url(wiki, "new"), data)
    assert response.status_code == 400
    assert response.json() == {"error": f"'{field}' must be a string"}


def test_create__readonly_key__403(client, key, wiki):
    key.can_write = False
    key.save()
    response = send(client, "post", page_url(wiki, "new"), {"title": "T"})
    assert response.status_code == 403
    assert not Page.objects.filter(path="new").exists()


def test_create__user_cannot_edit__403(client, wiki):
    wiki.perm_edit = constants.PERM_SU
    wiki.save()
    response = send(client, "post", page_url(wiki, "new"), {"title": "T"})
    assert response.status_code == 403


def test_create__restricted_key_with_write__ok(client, scoped_key, wiki):
    scoped_key.can_write = False
    scoped_key.save()
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki, can_write=True)
    response = send(client, "post", page_url(wiki, "new"), {"title": "T"})
    assert response.status_code == 201


def test_create__restricted_key_without_write__403(client, scoped_key, wiki):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki, can_write=False)
    response = send(client, "post", page_url(wiki, "new"), {"title": "T"})
    assert response.status_code == 403


# Update and delete


@pytest.mark.parametrize("method", ["put", "patch"])
def test_update__changes_given_fields(client, wiki, method):
    baker.make(Page, wiki=wiki, path="page", title="Old", content="Old content")
    response = send(client, method, page_url(wiki, "page"), {"title": "New"})
    assert response.status_code == 200
    assert response.json() == {"path": "page", "title": "New"}
    page = Page.objects.get(wiki=wiki, path="page")
    assert page.title == "New"
    assert page.content == "Old content"


def test_update__content(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="Old")
    send(client, "put", page_url(wiki, "page"), {"content": "New"})
    assert Page.objects.get(wiki=wiki, path="page").content == "New"


def test_update__markup_engine(client, wiki):
    engine = "plain"
    baker.make(Page, wiki=wiki, path="page", content="x")
    response = send(client, "patch", page_url(wiki, "page"), {"markup_engine": engine})
    assert response.status_code == 200
    assert Page.objects.get(wiki=wiki, path="page").markup_engine == engine


def test_update__bad_markup_engine__400(client, wiki):
    page = baker.make(Page, wiki=wiki, path="page", content="x")
    before = page.markup_engine
    response = send(client, "patch", page_url(wiki, "page"), {"markup_engine": "nope"})
    assert response.status_code == 400
    assert Page.objects.get(wiki=wiki, path="page").markup_engine == before


@pytest.mark.parametrize("data", [{}, {"markup_engine": ""}, {"markup_engine": None}])
def test_update__markup_engine_omitted_or_blank__unchanged(client, wiki, data):
    engine = "plain"
    baker.make(Page, wiki=wiki, path="page", markup_engine=engine)
    response = send(client, "patch", page_url(wiki, "page"), {"title": "T", **data})
    assert response.status_code == 200
    assert Page.objects.get(wiki=wiki, path="page").markup_engine == engine


def test_update__empty_title__400(client, wiki):
    baker.make(Page, wiki=wiki, path="page", title="Title")
    response = send(client, "patch", page_url(wiki, "page"), {"title": ""})
    assert response.status_code == 400
    assert Page.objects.get(wiki=wiki, path="page").title == "Title"


def test_update__empty_content__deletes(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="Old")
    response = send(client, "put", page_url(wiki, "page"), {"content": "  \n"})
    assert response.json() == {"deleted": True, "path": "page"}
    assert not Page.objects.filter(path="page").exists()


def test_update__locked__403(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="Old", is_locked=True)
    response = send(client, "put", page_url(wiki, "page"), {"content": "New"})
    assert response.status_code == 403
    assert Page.objects.get(wiki=wiki, path="page").content == "Old"


def test_update__missing__404(client, wiki):
    response = send(client, "put", page_url(wiki, "nope"), {"content": "New"})
    assert response.status_code == 404


def test_update__readonly_key__403(client, key, wiki):
    key.can_write = False
    key.save()
    baker.make(Page, wiki=wiki, path="page", content="Old")
    response = send(client, "put", page_url(wiki, "page"), {"content": "New"})
    assert response.status_code == 403
    assert Page.objects.get(wiki=wiki, path="page").content == "Old"


def test_update__invalid_json__400(client, wiki):
    baker.make(Page, wiki=wiki, path="page")
    response = client.put(
        page_url(wiki, "page"), data="{", content_type="application/json"
    )
    assert response.status_code == 400


def test_update__content_not_a_string__400(client, wiki):
    baker.make(Page, wiki=wiki, path="page", content="Old")
    response = send(client, "put", page_url(wiki, "page"), {"content": 5})
    assert response.status_code == 400
    assert Page.objects.get(wiki=wiki, path="page").content == "Old"


def test_delete__removes_page(client, wiki):
    baker.make(Page, wiki=wiki, path="page")
    response = client.delete(page_url(wiki, "page"))
    assert response.status_code == 200
    assert response.json() == {"deleted": True, "path": "page"}
    assert not Page.objects.filter(path="page").exists()


def test_delete__readonly_key__403(client, key, wiki):
    key.can_write = False
    key.save()
    baker.make(Page, wiki=wiki, path="page")
    assert client.delete(page_url(wiki, "page")).status_code == 403
    assert Page.objects.filter(path="page").exists()


def test_page__method_not_allowed__405(client, wiki):
    response = send(client, "put", reverse("powerwiki:api-wikis"), {})
    assert response.status_code == 405


# Search


def search(client, **params):
    return client.get(reverse("powerwiki:api-search"), {"q": "needle", **params})


def results(response):
    return response.json()["results"]


def test_search__finds_pages(client, wiki):
    baker.make(Page, wiki=wiki, path="a", title="Apple", content="about apples")
    baker.make(Page, wiki=wiki, path="b", title="Banana", content="about bananas")
    response = client.get(reverse("powerwiki:api-search"), {"q": "apples"})
    assert response.status_code == 200
    assert [(r["wiki_slug"], r["path"]) for r in results(response)] == [("slug", "a")]
    assert response.json()["next"] is None


def test_search__no_query__400(client, wiki):
    response = client.get(reverse("powerwiki:api-search"))
    assert response.status_code == 400


def test_search__only_wikis_the_key_can_read(client, scoped_key, wiki):
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    baker.make(Page, wiki=wiki, path="a", content="needle")
    baker.make(Page, wiki=other, path="b", content="needle")
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=wiki)
    assert [r["path"] for r in results(search(client))] == ["a"]


def test_search__only_wikis_the_user_can_read(client, wiki):
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=wiki, path="a", content="needle")
    baker.make(Page, wiki=secret, path="b", content="needle")
    assert [r["path"] for r in results(search(client))] == ["a"]


def test_search__filter_by_wiki(client, wiki):
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    baker.make(Page, wiki=wiki, path="a", content="needle")
    baker.make(Page, wiki=other, path="b", content="needle")
    assert [r["path"] for r in results(search(client, wiki="other"))] == ["b"]


def test_search__snippet_is_the_matching_part(client, wiki):
    content = "start " * 100 + "the needle is here " + "end " * 100
    baker.make(Page, wiki=wiki, path="a", content=content)
    (result,) = results(search(client))
    assert "needle" in result["snippet"]
    assert "[[pw:hl" not in result["snippet"]
    assert len(result["snippet"]) < len(content)


def make_matching_pages(wiki, count):
    for i in range(count):
        baker.make(Page, wiki=wiki, path=f"p{i:03}", title=f"P{i:03}", content="needle")


def test_search__default_limit_is_50(client, wiki):
    make_matching_pages(wiki, 55)
    assert len(results(search(client))) == 50


def test_search__limit(client, wiki):
    make_matching_pages(wiki, 10)
    assert len(results(search(client, limit=3))) == 3


def test_search__limit_capped_at_max(client, wiki, monkeypatch):
    monkeypatch.setattr(actions, "SEARCH_LIMIT_MAX", 4)
    make_matching_pages(wiki, 10)
    assert len(results(search(client, limit=100))) == 4


@pytest.mark.parametrize("limit", [0, -5])
def test_search__limit_below_one_becomes_one(client, wiki, limit):
    make_matching_pages(wiki, 3)
    assert len(results(search(client, limit=limit))) == 1


def test_search__negative_offset_becomes_zero(client, wiki):
    make_matching_pages(wiki, 3)
    response = search(client, offset=-4, limit=2)
    assert [r["path"] for r in results(response)] == ["p000", "p001"]


@pytest.mark.parametrize("param", ["limit", "offset"])
def test_search__not_an_integer__uses_default(client, wiki, param):
    make_matching_pages(wiki, 3)
    response = search(client, **{param: "x"})
    assert response.status_code == 200
    assert len(results(response)) == 3


def test_search__next__none_when_everything_returned(client, wiki):
    make_matching_pages(wiki, 3)
    assert search(client, limit=3).json()["next"] is None
    assert search(client, limit=10).json()["next"] is None


def test_search__next__link_when_more(client, wiki):
    make_matching_pages(wiki, 5)
    response = search(client, limit=2)
    assert len(results(response)) == 2
    next_url = response.json()["next"]
    assert next_url.startswith("http://testserver/")
    assert "offset=2" in next_url
    assert "limit=2" in next_url
    assert "q=needle" in next_url


def test_search__next__keeps_the_other_parameters(client, wiki):
    make_matching_pages(wiki, 3)
    next_url = search(client, limit=1, wiki="slug").json()["next"]
    assert "wiki=slug" in next_url


def test_search__following_next_pages_through_everything(client, wiki):
    make_matching_pages(wiki, 5)
    paths = []
    response = search(client, limit=2)
    while True:
        paths += [r["path"] for r in results(response)]
        next_url = response.json()["next"]
        if not next_url:
            break
        response = client.get(next_url)
    assert paths == [f"p{i:03}" for i in range(5)]


def test_search__next__uses_capped_limit(client, wiki, monkeypatch):
    monkeypatch.setattr(actions, "SEARCH_LIMIT_MAX", 2)
    make_matching_pages(wiki, 5)
    next_url = search(client, limit=100).json()["next"]
    assert "limit=2" in next_url
    assert "offset=2" in next_url


# Nested wikis


@pytest.fixture
def tree(db):
    """a > a.b > a.b.c, and a separate root x - all public"""
    kwargs = {"perm_read": constants.PERM_PUBLIC, "perm_edit": constants.PERM_PUBLIC}
    a = Wiki.objects.create(title="A", slug_part="a", **kwargs)
    b = Wiki.objects.create(title="B", slug_part="b", parent=a, **kwargs)
    c = Wiki.objects.create(title="C", slug_part="c", parent=b, **kwargs)
    x = Wiki.objects.create(title="X", slug_part="x", **kwargs)
    return a, b, c, x


def test_nested__list_wikis__slug_and_parent(client, tree):
    found = client.get(reverse("powerwiki:api-wikis")).json()["results"]
    assert {w["slug"]: w["parent"] for w in found} == {
        "a": None,
        "a.b": "a",
        "a.b.c": "a.b",
        "x": None,
    }


def test_nested__get_page__by_slug(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=c, path="p", title="P", content="Hello")
    data = client.get(page_url(c, "p"), {"content": ""}).json()
    assert data["wiki_slug"] == "a.b.c"
    assert data["content"] == "Hello"


def test_nested__create_page(client, tree):
    a, b, c, x = tree
    response = send(client, "post", page_url(b, "new"), {"title": "T", "content": "x"})
    assert response.status_code == 201
    assert Page.objects.get(wiki=b, path="new")


def test_nested__plain_slug_of_child__404(client, tree):
    response = client.get(reverse("powerwiki:api-page-list", kwargs={"wiki_slug": "b"}))
    assert response.status_code == 404


def test_nested__search__results_use_slug(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=c, path="p", title="P", content="needle")
    found = results(search(client))
    assert [(r["wiki_slug"], r["path"]) for r in found] == [("a.b.c", "p")]


def test_nested__search__wiki_includes_descendants(client, tree):
    a, b, c, x = tree
    for wiki in tree:
        Page.objects.create(wiki=wiki, path="p", title="P", content="needle")
    found = results(search(client, wiki="a.b"))
    assert {r["wiki_slug"] for r in found} == {"a.b", "a.b.c"}


def test_nested__search__several_wikis_and_descendants(client, tree):
    a, b, c, x = tree
    for wiki in tree:
        Page.objects.create(wiki=wiki, path="p", title="P", content="needle")
    response = client.get(
        reverse("powerwiki:api-search"), {"q": "needle", "wiki": ["a.b.c", "x"]}
    )
    assert {r["wiki_slug"] for r in results(response)} == {"a.b.c", "x"}


def test_nested__search__only_readable_descendants(client, tree):
    a, b, c, x = tree
    a.perm_read = constants.PERM_SU
    a.save()
    for wiki in tree:
        Page.objects.create(wiki=wiki, path="p", title="P", content="needle")
    # Public children of a private parent are readable, the parent isn't
    found = results(search(client))
    assert {r["wiki_slug"] for r in found} == {"a.b", "a.b.c", "x"}


def test_nested__search__stricter_child_still_readable(client, tree):
    a, b, c, x = tree
    c.perm_read = constants.PERM_SU
    c.save()
    for wiki in tree:
        Page.objects.create(wiki=wiki, path="p", title="P", content="needle")
    # Access on a parent always reaches its descendants
    found = results(search(client, wiki="a"))
    assert {r["wiki_slug"] for r in found} == {"a", "a.b", "a.b.c"}


def test_nested__asset_in_nested_wiki_page(client, tree):
    a, b, c, x = tree
    asset = baker.make(Asset, wiki=c, name="pic", _create_files=True)
    page = Page.objects.create(wiki=c, path="p", title="P", content="![x](asset:pic)")
    assert list(asset.pages.all()) == [page]
