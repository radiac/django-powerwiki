"""
wiki_update management command
"""

from io import StringIO

import pytest
from django.core.management import call_command
from model_bakery import baker

from django_powerwiki.models import Asset, Page, Wiki


@pytest.fixture
def stale(wiki):
    """
    A page whose asset usage is out of date, as if the asset was uploaded after the
    page was saved
    """
    page = baker.make(Page, wiki=wiki, path="page", content="![x](asset:late)")
    asset = baker.make(Asset, wiki=wiki, name="late", file="x/late.png")
    assert list(asset.pages.all()) == []
    return page, asset


def run(*args):
    out = StringIO()
    call_command("wiki_update", *args, stdout=out)
    return out.getvalue()


def test_wiki_update__rebuilds_asset_usage(stale):
    page, asset = stale
    run()
    assert list(asset.pages.all()) == [page]


def test_wiki_update__reports_count(stale):
    assert "1 page(s)" in run()


def test_wiki_update__wiki_option__limits_to_wiki(stale):
    page, asset = stale
    other = baker.make(Wiki, slug_part="other")
    out = run("--wiki", other.slug)
    assert "0 page(s)" in out
    assert list(asset.pages.all()) == []
    run("--wiki", "slug")
    assert list(asset.pages.all()) == [page]


def test_wiki_update__page_option__limits_to_page(stale, wiki):
    page, asset = stale
    baker.make(Page, wiki=wiki, path="other", content="x")
    assert "1 page(s)" in run("--wiki", "slug", "--page", "page")
    assert list(asset.pages.all()) == [page]


def test_wiki_update__rebuilds_page_links(wiki):
    page = baker.make(Page, wiki=wiki, path="page", content="[x](wiki:late)")
    late = baker.make(Page, wiki=wiki, path="late", content="Created after")
    page.links.clear()
    assert list(page.links.all()) == []
    run()
    assert list(page.links.all()) == [late]


def test_rebuilds_search_text(wiki):
    page = Page.objects.create(
        wiki=wiki, path="p", title="P", content="**bold**", markup_engine="markdown"
    )
    Page.objects.filter(pk=page.pk).update(search_text="")
    call_command("wiki_update")
    page.refresh_from_db()
    assert page.search_text == "bold"
