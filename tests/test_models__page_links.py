"""
Pages keep track of the pages they link to
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from model_bakery import baker

from django_powerwiki import app_settings, constants
from django_powerwiki.models import Page, Wiki


@pytest.fixture
def target(wiki):
    return baker.make(Page, wiki=wiki, path="target", title="Target")


def make_page(wiki, content, path="page"):
    return baker.make(Page, wiki=wiki, path=path, content=content)


def test_page_save__link__tracked(wiki, target):
    page = make_page(wiki, "[go](wiki:target)")
    assert list(page.links.all()) == [target]
    assert list(target.backlinks.all()) == [page]


def test_page_save__relative_link__tracked(wiki, target):
    page = make_page(wiki, "[go](target)")
    assert list(page.links.all()) == [target]


def test_page_save__link_with_own_wiki_slug__tracked(wiki, target):
    page = make_page(wiki, "[go](wiki:slug:target)")
    assert list(page.links.all()) == [target]


def test_page_save__link_to_nested_page__tracked(wiki):
    nested = baker.make(Page, wiki=wiki, path="a/b/c")
    page = make_page(wiki, "[go](wiki:a/b/c)")
    assert list(page.links.all()) == [nested]


def test_page_save__link_to_front_page__tracked(wiki):
    front = baker.make(Page, wiki=wiki, path=app_settings.FRONT_PATH)
    page = make_page(wiki, f"[home](wiki:{app_settings.FRONT_PATH})")
    assert list(page.links.all()) == [front]


def test_page_save__cross_wiki_link__tracked(wiki):
    other = baker.make(Wiki, slug_part="other")
    theirs = baker.make(Page, wiki=other, path="theirs")
    page = make_page(wiki, "[go](wiki:other:theirs)")
    assert list(page.links.all()) == [theirs]


def test_page_save__link_to_unreadable_wiki__still_tracked(wiki):
    """
    Links are stored whatever the permissions; backlinks are filtered on display
    """
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    theirs = baker.make(Page, wiki=secret, path="theirs")
    page = make_page(wiki, "[go](wiki:secret:theirs)")
    assert list(page.links.all()) == [theirs]


def test_page_save__missing_page__not_tracked(wiki):
    page = make_page(wiki, "[go](wiki:nowhere)")
    assert list(page.links.all()) == []


def test_page_save__external_link__not_tracked(wiki, target):
    page = make_page(wiki, "[go](https://example.com/target/)")
    assert list(page.links.all()) == []


def test_page_save__self_link__not_tracked(wiki):
    page = make_page(wiki, "[me](wiki:page)")
    assert list(page.links.all()) == []
    assert list(page.backlinks.all()) == []


def test_page_save__repeated_link__tracked_once(wiki, target):
    page = make_page(wiki, "[a](wiki:target) [b](wiki:target)")
    assert list(page.links.all()) == [target]
    assert page.refs == ["slug:target"]


def test_page_save__several_links__all_tracked(wiki, target):
    other = baker.make(Page, wiki=wiki, path="other")
    page = make_page(wiki, "[a](wiki:target) [b](wiki:other)")
    assert set(page.links.all()) == {target, other}


def test_page_save__link_removed__no_longer_tracked(wiki, target):
    page = make_page(wiki, "[go](wiki:target)")
    page.content = "nothing"
    page.save()
    assert list(page.links.all()) == []
    assert list(target.backlinks.all()) == []


def test_page_save__link_added__tracked(wiki, target):
    page = make_page(wiki, "nothing")
    page.content = "[go](wiki:target)"
    page.save()
    assert list(page.links.all()) == [target]


def test_page_save__links_are_one_way(wiki, target):
    make_page(wiki, "[go](wiki:target)")
    assert list(target.links.all()) == []


def test_page_deleted__links_removed(wiki, target):
    page = make_page(wiki, "[go](wiki:target)")
    target.delete()
    assert list(page.links.all()) == []


def test_page_save__refs__include_missing_pages(wiki, target):
    page = make_page(wiki, "[a](wiki:target) [b](wiki:nowhere) [c](wiki:other:x)")
    page.refresh_from_db()
    assert page.refs == ["other:x", "slug:nowhere", "slug:target"]


def test_page_save__refs__exclude_self_and_external(wiki):
    page = make_page(wiki, "[me](wiki:page) [x](https://example.com/)")
    page.refresh_from_db()
    assert page.refs == []


def test_page_create__earlier_link__linked(wiki):
    page = make_page(wiki, "[go](wiki:later)")
    later = baker.make(Page, wiki=wiki, path="later")
    assert list(later.backlinks.all()) == [page]
    assert list(page.links.all()) == [later]


def test_page_create__earlier_cross_wiki_link__linked(wiki):
    other = baker.make(Wiki, slug_part="other")
    page = make_page(wiki, "[go](wiki:other:later)")
    later = baker.make(Page, wiki=other, path="later")
    assert list(later.backlinks.all()) == [page]


def test_page_create__similar_path__not_linked(wiki):
    make_page(wiki, "[go](wiki:later-on)")
    later = baker.make(Page, wiki=wiki, path="later")
    assert list(later.backlinks.all()) == []


def test_page_create__link_with_different_case__linked(wiki):
    """
    Paths are normalised, so a link to Later is a link to later
    """
    page = make_page(wiki, "[go](wiki:Later)")
    later = baker.make(Page, wiki=wiki, path="later")
    assert list(later.backlinks.all()) == [page]


def test_page_create__underscore_in_path__linked_exactly(wiki):
    """
    _ is a wildcard in a LIKE query, so check it isn't treated as one
    """
    make_page(wiki, "[go](wiki:a_b)", path="p1")
    page = make_page(wiki, "[go](wiki:a-b)", path="p2")
    target = baker.make(Page, wiki=wiki, path="a-b")
    assert list(target.backlinks.all()) == [page]


def test_page_recreated__links_restored(wiki, target):
    page = make_page(wiki, "[go](wiki:target)")
    target.delete()
    assert list(page.links.all()) == []
    again = baker.make(Page, wiki=wiki, path="target")
    assert list(again.backlinks.all()) == [page]


def test_page_resave__does_not_search_referrers(
    wiki, target, django_assert_max_num_queries
):
    target.title = "Changed"
    with CaptureQueriesContext(connection) as ctx:
        target.save()
    assert not any(
        "refs" in q["sql"] and "LIKE" in q["sql"] for q in ctx.captured_queries
    )


def test_page_save__query_count_independent_of_link_count(wiki):
    def save_page_linking_to(count, path):
        content = []
        for i in range(count):
            other = baker.make(Wiki, slug_part=f"{path}-wiki-{i}")
            baker.make(Page, wiki=other, path="target")
            content.append(f"[x](wiki:{other.slug}:target)")
        with CaptureQueriesContext(connection) as ctx:
            make_page(wiki, " ".join(content), path=path)
        return len(ctx)

    assert save_page_linking_to(10, "many") == save_page_linking_to(1, "one")


def test_page_as_ref__describes_the_page(wiki):
    page = baker.make(Page, wiki=wiki, path="a/b", title="Title")
    assert page.as_ref() == {
        "id": page.pk,
        "wiki_slug": "slug",
        "wiki_title": wiki.title,
        "path": "a/b",
        "title": "Title",
    }
