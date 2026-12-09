"""
Asset detail view
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import resolve, reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Asset, Page, Wiki, WikiUserPermission


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki, slug_part="slug", title="Wiki", perm_read=constants.PERM_PUBLIC
    )


@pytest.fixture
def image(wiki):
    return baker.make(Asset, wiki=wiki, name="logo", file="powerwiki/slug/logo.png")


def asset_url(wiki, name):
    return reverse("powerwiki:asset", args=[wiki.slug, name])


def test_asset__public__200(client, wiki, image):
    response = client.get(asset_url(wiki, "logo"))
    assert response.status_code == 200
    assert "logo" in response.content.decode()


def test_asset__unknown__404(client, wiki):
    assert client.get(asset_url(wiki, "nope")).status_code == 404


def test_asset__uppercase_name__redirects_to_lowercase(client, wiki, image):
    response = client.get(asset_url(wiki, "LOGO"))
    assert response.status_code == 302
    assert response["Location"] == asset_url(wiki, "logo")


def test_asset__other_wiki__404(client, wiki, image):
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    assert client.get(asset_url(other, "logo")).status_code == 404


def test_asset__private_wiki_anonymous__redirected_to_login(client, wiki, image):
    wiki.perm_read = constants.PERM_USERS
    wiki.save()
    response = client.get(asset_url(wiki, "logo"))
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_asset__no_read_permission__403(client, wiki, image):
    wiki.perm_read = constants.PERM_SU
    wiki.save()
    client.force_login(baker.make(get_user_model()))
    assert client.get(asset_url(wiki, "logo")).status_code == 403


def test_asset__image__shows_preview(client, wiki, image):
    html = client.get(asset_url(wiki, "logo")).content.decode()
    assert '<img src="/media/powerwiki/slug/logo.png"' in html


def test_asset__not_an_image__no_preview_but_download_link(client, wiki):
    baker.make(Asset, wiki=wiki, name="doc", file="powerwiki/slug/doc.pdf")
    html = client.get(asset_url(wiki, "doc")).content.decode()
    assert "<img" not in html
    assert 'href="/media/powerwiki/slug/doc.pdf"' in html


def test_asset__used_on_pages__listed(client, wiki, image):
    baker.make(
        Page, wiki=wiki, path="one", title="Page One", content="![x](asset:logo)"
    )
    baker.make(
        Page, wiki=wiki, path="two", title="Page Two", content="![x](asset:logo)"
    )
    baker.make(Page, wiki=wiki, path="three", title="Unrelated", content="Nope")
    html = client.get(asset_url(wiki, "logo")).content.decode()
    assert "Page One" in html and "Page Two" in html
    assert "Unrelated" not in html
    assert 'href="/wiki/slug/one/"' in html


def test_asset__unused__says_so(client, wiki, image):
    html = client.get(asset_url(wiki, "logo")).content.decode()
    assert "Not used on any pages." in html


def test_asset__edit_link_only_for_editors(client, wiki, image):
    wiki.perm_edit = constants.PERM_SU
    wiki.save()
    edit_url = reverse("powerwiki:asset-edit", args=[wiki.slug, "logo"])
    assert edit_url not in client.get(asset_url(wiki, "logo")).content.decode()

    editor = baker.make(get_user_model())
    baker.make(WikiUserPermission, wiki=wiki, user=editor, can_edit=True)
    client.force_login(editor)
    assert edit_url in client.get(asset_url(wiki, "logo")).content.decode()


def test_asset__used_on_pages__constant_queries(
    client, wiki, image, django_assert_max_num_queries
):
    for i in range(10):
        baker.make(Page, wiki=wiki, path=f"p{i}", content="![x](asset:logo)")
    with django_assert_max_num_queries(10):
        client.get(asset_url(wiki, "logo"))


def test_asset_edit__url_resolves_to_edit_view(wiki, image):
    """
    The edit url must not be swallowed by the asset url, which would see the asset
    name as "logo/_edit"
    """
    match = resolve(reverse("powerwiki:asset-edit", args=[wiki.slug, "logo"]))
    assert match.url_name == "asset-edit"
    assert match.kwargs["asset_name"] == "logo"


def test_asset_edit__editor__200(client, wiki, image):
    wiki.perm_edit = constants.PERM_PUBLIC
    wiki.save()
    response = client.get(reverse("powerwiki:asset-edit", args=[wiki.slug, "logo"]))
    assert response.status_code == 200
