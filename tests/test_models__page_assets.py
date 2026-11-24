"""
Pages keep track of the assets they use
"""

import pytest
from django.core.files.storage import FileSystemStorage
from django.db import connection
from django.test.utils import CaptureQueriesContext
from model_bakery import baker

from powerwiki.models import Asset, Page, Wiki


@pytest.fixture
def image(wiki):
    return baker.make(Asset, wiki=wiki, name="logo", file="powerwiki/slug/logo.png")


def make_page(wiki, content, path="page"):
    return baker.make(Page, wiki=wiki, path=path, content=content)


def test_page_save__asset_image__tracked(wiki, image):
    page = make_page(wiki, "![Logo](asset:logo)")
    assert list(page.assets.all()) == [image]
    assert list(image.pages.all()) == [page]


def test_page_save__asset_link__tracked(wiki, image):
    page = make_page(wiki, "[download](asset:logo)")
    assert list(page.assets.all()) == [image]


def test_page_save__asset_with_own_wiki_slug__tracked(wiki, image):
    page = make_page(wiki, "![Logo](asset:slug:logo)")
    assert list(page.assets.all()) == [image]


def test_page_save__rest_page__tracked(wiki, image):
    page = baker.make(
        Page,
        wiki=wiki,
        path="page",
        markup_engine="powerwiki.markup.rest.RestructuredText",
        content=".. image:: asset:logo",
    )
    assert list(page.assets.all()) == [image]


def test_page_save__no_assets__none_tracked(wiki, image):
    page = make_page(wiki, "Just text")
    assert list(page.assets.all()) == []


def test_page_save__missing_asset__not_tracked(wiki, image):
    page = make_page(wiki, "![Nope](asset:nope)")
    assert list(page.assets.all()) == []


def test_page_save__repeated_asset__tracked_once(wiki, image):
    page = make_page(wiki, "![a](asset:logo) ![b](asset:logo)")
    assert list(page.assets.all()) == [image]


def test_page_save__several_assets__all_tracked(wiki, image):
    other = baker.make(Asset, wiki=wiki, name="other", file="powerwiki/slug/o.png")
    page = make_page(wiki, "![a](asset:logo) ![b](asset:other)")
    assert set(page.assets.all()) == {image, other}


def test_page_save__asset_removed_from_content__no_longer_tracked(wiki, image):
    page = make_page(wiki, "![Logo](asset:logo)")
    page.content = "No more logo"
    page.save()
    assert list(page.assets.all()) == []


def test_page_save__asset_added_to_content__tracked(wiki, image):
    page = make_page(wiki, "Nothing yet")
    page.content = "![Logo](asset:logo)"
    page.save()
    assert list(page.assets.all()) == [image]


def test_page_save__other_wiki_asset__not_tracked(wiki, image):
    """
    Another wiki's assets are not tracked, so a wiki's usage lists never expose
    pages from other wikis
    """
    other_wiki = baker.make(Wiki, slug="other")
    foreign = baker.make(Asset, wiki=other_wiki, name="theirs", file="x/theirs.png")
    page = make_page(wiki, "![Theirs](asset:other:theirs)")
    assert list(page.assets.all()) == []
    assert list(foreign.pages.all()) == []


def test_page_save__same_asset_name_in_other_wiki__not_mixed_up(wiki, image):
    other_wiki = baker.make(Wiki, slug="other")
    foreign = baker.make(Asset, wiki=other_wiki, name="logo", file="x/logo.png")
    page = make_page(wiki, "![Logo](asset:logo)")
    assert list(page.assets.all()) == [image]
    assert list(foreign.pages.all()) == []


def test_page_save__storage_urls_unrelated_to_media_url__tracked(
    monkeypatch, wiki, image
):
    """
    Tracking must not depend on what the storage's urls look like; storages such as
    S3 can serve files from a different host, with signed urls
    """
    monkeypatch.setattr(
        FileSystemStorage,
        "url",
        lambda self, name: f"https://cdn.example.com/{name}?signature=abc",
    )
    page = make_page(wiki, "![Logo](asset:logo)")
    assert list(page.assets.all()) == [image]


def test_page_save__unreadable_wiki__still_tracked(wiki, image):
    wiki.perm_read = 3
    wiki.save()
    page = make_page(wiki, "![Logo](asset:logo)")
    assert list(page.assets.all()) == [image]


def test_page_save__asset_page_shared__both_listed(wiki, image):
    one = make_page(wiki, "![Logo](asset:logo)", path="one")
    two = make_page(wiki, "![Logo](asset:logo)", path="two")
    assert set(image.pages.all()) == {one, two}


def test_page_save__query_count_independent_of_asset_count(wiki):
    def save_page_using(count, path):
        names = [f"{path}-{i}" for i in range(count)]
        for name in names:
            baker.make(Asset, wiki=wiki, name=name, file=f"x/{name}.png")
        content = " ".join(f"![x](asset:{name})" for name in names)
        with CaptureQueriesContext(connection) as ctx:
            make_page(wiki, content, path=path)
        return len(ctx)

    # Not counting the queries to create the page itself, which the factory adds
    assert save_page_using(10, "many") == save_page_using(1, "one")


def test_asset_deleted__page_loses_it(wiki, image):
    page = make_page(wiki, "![Logo](asset:logo)")
    image.delete()
    assert list(page.assets.all()) == []


def test_asset_is_image(wiki):
    png = Asset(wiki=wiki, name="a", file="x/a.PNG")
    pdf = Asset(wiki=wiki, name="b", file="x/b.pdf")
    assert png.is_image is True
    assert pdf.is_image is False
