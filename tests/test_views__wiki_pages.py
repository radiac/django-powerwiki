"""
Wiki page tree and asset listing views
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Asset, Page, Wiki


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki, slug_part="slug", title="Wiki", perm_read=constants.PERM_PUBLIC
    )


def pages_url(wiki):
    return reverse("powerwiki:wiki-pages", args=[wiki.slug])


def assets_url(wiki):
    return reverse("powerwiki:wiki-assets", args=[wiki.slug])


def make_asset(wiki, name):
    return baker.make(Asset, wiki=wiki, name=name, file=f"powerwiki/slug/{name}.png")


#
# Access
#


@pytest.mark.parametrize("url", [pages_url, assets_url])
def test_listing__public_wiki__200_for_anonymous(client, wiki, url):
    assert client.get(url(wiki)).status_code == 200


@pytest.mark.parametrize("url", [pages_url, assets_url])
def test_listing__private_wiki_anonymous__redirected_to_login(client, wiki, url):
    wiki.perm_read = constants.PERM_USERS
    wiki.save()
    response = client.get(url(wiki))
    assert response.status_code == 302
    assert "login" in response["Location"]


@pytest.mark.parametrize("url", [pages_url, assets_url])
def test_listing__no_read_permission__403(client, wiki, url):
    wiki.perm_read = constants.PERM_SU
    wiki.save()
    client.force_login(baker.make(get_user_model()))
    assert client.get(url(wiki)).status_code == 403


@pytest.mark.parametrize("name", ["wiki-pages", "wiki-assets"])
def test_listing__unknown_wiki__404(client, db, name):
    assert client.get(reverse(f"powerwiki:{name}", args=["nope"])).status_code == 404


#
# Page tree
#


def test_pages__lists_pages_nested(client, wiki):
    baker.make(Page, wiki=wiki, path="guide", title="The Guide")
    baker.make(Page, wiki=wiki, path="guide/start", title="Getting Started")
    html = client.get(pages_url(wiki)).content.decode()
    assert "The Guide" in html
    assert "Getting Started" in html
    assert html.index("The Guide") < html.index("Getting Started")
    assert "/wiki/slug/guide/start/" in html


def test_pages__missing_parent__flagged(client, wiki):
    baker.make(Page, wiki=wiki, path="section/page", title="Child")
    html = client.get(pages_url(wiki)).content.decode()
    assert 'href="/wiki/slug/section/" data-missing="True"' in html
    assert 'href="/wiki/slug/section/page/" data-missing' not in html


def test_pages__titles_escaped(client, wiki):
    baker.make(Page, wiki=wiki, path="x", title="<script>alert(1)</script>")
    html = client.get(pages_url(wiki)).content.decode()
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_pages__other_wiki_pages__not_listed(client, wiki):
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    baker.make(Page, wiki=other, path="secret", title="Other Wiki Page")
    assert "Other Wiki Page" not in client.get(pages_url(wiki)).content.decode()


#
# Asset listing
#


def test_assets__lists_assets_by_name(client, wiki):
    make_asset(wiki, "zebra")
    make_asset(wiki, "apple")
    html = client.get(assets_url(wiki)).content.decode()
    assert html.index("apple") < html.index("zebra")
    assert "/wiki/slug/_asset/apple/" in html
    assert "powerwiki/slug/apple.png" in html


def test_assets__none__says_so(client, wiki):
    assert "No assets in this wiki." in client.get(assets_url(wiki)).content.decode()


def test_assets__other_wiki_assets__not_listed(client, wiki):
    other = baker.make(Wiki, slug_part="other", perm_read=constants.PERM_PUBLIC)
    make_asset(other, "elsewhere")
    assert "elsewhere" not in client.get(assets_url(wiki)).content.decode()


def test_assets__paginated(client, wiki):
    for i in range(30):
        make_asset(wiki, f"asset-{i:02d}")
    first = client.get(assets_url(wiki)).content.decode()
    second = client.get(assets_url(wiki), {"page": 2}).content.decode()
    assert "asset-00" in first and "asset-24" in first
    assert "asset-25" not in first
    assert "asset-25" in second and "asset-29" in second
    assert "asset-00" not in second
    assert "Page 1 of 2" in first


@pytest.mark.parametrize("page", ["junk", "99", "-1"])
def test_assets__bad_page_number__still_200(client, wiki, page):
    make_asset(wiki, "one")
    response = client.get(assets_url(wiki), {"page": page})
    assert response.status_code == 200


def test_assets__constant_queries(client, wiki, django_assert_max_num_queries):
    for i in range(10):
        make_asset(wiki, f"asset-{i}")
    with django_assert_max_num_queries(8):
        client.get(assets_url(wiki))


def test_assets__shows_pages_using_each_asset(client, wiki):
    make_asset(wiki, "used")
    make_asset(wiki, "unused")
    baker.make(
        Page, wiki=wiki, path="p", title="Using Page", content="![x](asset:used)"
    )
    html = client.get(assets_url(wiki)).content.decode()
    assert "Using Page" in html
    assert "Not used on any pages" in html


def test_assets__with_usage__constant_queries(
    client, wiki, django_assert_max_num_queries
):
    for i in range(10):
        make_asset(wiki, f"asset-{i}")
        baker.make(
            Page,
            wiki=wiki,
            path=f"p{i}",
            title=f"P{i}",
            content=f"![x](asset:asset-{i})",
        )
    with django_assert_max_num_queries(8):
        client.get(assets_url(wiki))


#
# Sidebar links
#


def test_show__sidebar_links_to_listings(client, wiki):
    html = client.get(reverse("powerwiki:page", args=[wiki.slug])).content.decode()
    assert pages_url(wiki) in html
    assert assets_url(wiki) in html
