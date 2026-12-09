"""
Test conversion functions in html.py
"""

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test.html import parse_html
from django.test.utils import CaptureQueriesContext

from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.html import process
from django_powerwiki.models import Asset, Page, Wiki, WikiUserPermission


def test_process__sample__links_are_updated(wiki, page, asset):
    # The viewer can read the wiki the assets are in
    wiki.perm_read = constants.PERM_PUBLIC
    wiki.save()
    raw = f"""
    <p><a href="/app">example</a></p>
    <p><a href="other">other</a></p>
    <p><a href="wiki:sibling">sibling</a></p>
    <p><img src="asset:{asset.name}"></p>
    """
    expected = f"""
    <p>
        <a href="/app">example</a>
    </p>
    <p>
        <a
            href="/wiki/slug/parent/other/"
            data-edit="/wiki/slug/parent/other/_edit/"
            data-missing="True"
            class="powerwiki__wiki"
        >other</a>
    </p>
    <p>
        <a
            href="/wiki/slug/sibling/"
            data-edit="/wiki/slug/sibling/_edit/"
            data-missing="True"
            class="powerwiki__wiki"
        >sibling</a>
    </p>
    <p>
        <img
            src="{asset.file.url}"
            data-edit="/wiki/slug/_asset/{asset.name}/_edit/"
            class="powerwiki__asset"
        >
    </p>
    """

    processed = process(raw, wiki=wiki, page=page, user=AnonymousUser())
    assert parse_html(processed) == parse_html(expected)


def _link_html(slugs):
    return "".join(f'<p><a href="wiki:{slug}:target">{slug}</a></p>' for slug in slugs)


def test_process__links_to_unreadable_wikis__not_resolved(wiki, page):
    public = baker.make(Wiki, slug_part="open", perm_read=constants.PERM_PUBLIC)
    private = baker.make(Wiki, slug_part="closed", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=public, path="target")
    baker.make(Page, wiki=private, path="target")

    processed = process(
        _link_html(["open", "closed"]),
        wiki=wiki,
        page=page,
        user=AnonymousUser(),
    )

    open_tag, closed_tag = BeautifulSoup(processed, "html.parser").find_all("a")
    assert not open_tag.has_attr("data-missing")
    assert closed_tag.has_attr("data-missing")


def test_process__links_to_user_permission_wiki__resolved(wiki, page):
    user = baker.make(get_user_model())
    private = baker.make(Wiki, slug_part="closed", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=private, path="target")
    baker.make(WikiUserPermission, wiki=private, user=user)

    processed = process(_link_html(["closed"]), wiki=wiki, page=page, user=user)

    (tag,) = BeautifulSoup(processed, "html.parser").find_all("a")
    assert not tag.has_attr("data-missing")


def test_process__links_to_many_wikis__one_permission_query(wiki, page):
    """
    Permission checks for linked wikis are done in bulk, not once per wiki
    """
    user = baker.make(get_user_model())
    slugs = [f"w{i}" for i in range(10)]
    for slug in slugs:
        baker.make(Wiki, slug_part=slug, perm_read=constants.PERM_SU)

    with CaptureQueriesContext(connection) as ctx:
        process(_link_html(slugs), wiki=wiki, page=page, user=user)

    permission_queries = [
        q for q in ctx.captured_queries if "powerwiki_wikiuserpermission" in q["sql"]
    ]
    assert len(permission_queries) == 1


def test_process__tags_without_the_link_attribute__ignored(wiki, page):
    """An anchor with no href, or an image with no src, has no link to resolve"""
    html = '<p><a name="top">anchor</a> <img alt="x"></p>'
    result = process(html, wiki=wiki, page=page, user=AnonymousUser())
    assert 'name="top"' in result
    assert "powerwiki__" not in result


def _asset_html(slug, name):
    return f'<p><img src="asset:{slug}:{name}"></p>'


def test_process__asset_in_readable_wiki__resolved(wiki, page):
    public = baker.make(Wiki, slug_part="open", perm_read=constants.PERM_PUBLIC)
    asset = baker.make(Asset, wiki=public, name="pic", _create_files=True)

    processed = process(
        _asset_html("open", "pic"), wiki=wiki, page=page, user=AnonymousUser()
    )

    (tag,) = BeautifulSoup(processed, "html.parser").find_all("img")
    assert tag["src"] == asset.file.url
    assert not tag.has_attr("data-missing")


def test_process__asset_in_unreadable_wiki__not_resolved(wiki, page):
    private = baker.make(Wiki, slug_part="closed", perm_read=constants.PERM_SU)
    baker.make(Asset, wiki=private, name="pic", _create_files=True)

    processed = process(
        _asset_html("closed", "pic"), wiki=wiki, page=page, user=AnonymousUser()
    )

    (tag,) = BeautifulSoup(processed, "html.parser").find_all("img")
    # No url for the file, and it looks the same as an asset which doesn't exist
    assert tag["src"] == ""
    assert tag.has_attr("data-missing")


def test_process__unreadable_wiki_asset__same_as_asset_which_does_not_exist(wiki, page):
    private = baker.make(Wiki, slug_part="closed", perm_read=constants.PERM_SU)
    baker.make(Asset, wiki=private, name="real", _create_files=True)

    def render(name):
        processed = process(
            _asset_html("closed", name), wiki=wiki, page=page, user=AnonymousUser()
        )
        return BeautifulSoup(processed, "html.parser").find("img").attrs

    real, fake = render("real"), render("fake")
    assert real.keys() == fake.keys()
    assert real["src"] == fake["src"] == ""


def test_process__asset_in_user_permission_wiki__resolved(wiki, page):
    user = baker.make(get_user_model())
    private = baker.make(Wiki, slug_part="closed", perm_read=constants.PERM_SU)
    asset = baker.make(Asset, wiki=private, name="pic", _create_files=True)
    baker.make(WikiUserPermission, wiki=private, user=user)

    processed = process(_asset_html("closed", "pic"), wiki=wiki, page=page, user=user)

    (tag,) = BeautifulSoup(processed, "html.parser").find_all("img")
    assert tag["src"] == asset.file.url


def test_process__assets_in_many_wikis__one_permission_query(wiki, page):
    user = baker.make(get_user_model())
    slugs = [f"w{i}" for i in range(10)]
    for slug in slugs:
        baker.make(Wiki, slug_part=slug, perm_read=constants.PERM_SU)
    html = "".join(_asset_html(slug, "pic") for slug in slugs)

    with CaptureQueriesContext(connection) as ctx:
        process(html, wiki=wiki, page=page, user=user)

    permission_queries = [
        q for q in ctx.captured_queries if "powerwiki_wikiuserpermission" in q["sql"]
    ]
    assert len(permission_queries) == 1
