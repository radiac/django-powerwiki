"""
Page search without Postgres: every term must match the title or content, and each
result gets a snippet with the first match highlighted
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import connection, models
from model_bakery import baker

from django_powerwiki.models import SNIPPET_START, SNIPPET_STOP, Page


plain_search_only = pytest.mark.skipif(
    connection.vendor == "postgresql",
    reason="Tests the snippets built for plain search; Postgres builds its own",
)


@pytest.fixture
def pages(wiki):
    return {
        "both": baker.make(
            Page,
            wiki=wiki,
            path="both",
            title="Alpha",
            content="The quick brown fox jumps over the lazy dog",
        ),
        "title": baker.make(
            Page, wiki=wiki, path="title", title="Fox hunting", content="Unrelated"
        ),
        "none": baker.make(
            Page, wiki=wiki, path="none", title="Beta", content="Nothing to see"
        ),
    }


def paths(results):
    return {p.path for p in results}


def test_search__single_term__matches_title_or_content(pages):
    assert paths(Page.objects.search("fox")) == {"both", "title"}


def test_search__case_insensitive(pages):
    assert paths(Page.objects.search("FOX")) == {"both", "title"}


def test_search__multiple_terms__all_must_match(pages):
    assert paths(Page.objects.search("quick dog")) == {"both"}


def test_search__terms_may_be_split_across_title_and_content(pages):
    assert paths(Page.objects.search("alpha lazy")) == {"both"}


def test_search__terms_need_not_be_adjacent_or_ordered(pages):
    assert paths(Page.objects.search("dog quick")) == {"both"}


def test_search__no_match__empty(pages):
    assert list(Page.objects.search("zebra")) == []


@pytest.mark.parametrize("query", ["", "   "])
def test_search__blank_query__empty(pages, query):
    assert list(Page.objects.search(query)) == []


def test_search__can_be_filtered_first(pages, wiki):
    other = baker.make(
        Page, wiki=baker.make("powerwiki.Wiki", slug_part="other"), title="Fox"
    )
    assert paths(Page.objects.filter(wiki=wiki).search("fox")) == {"both", "title"}
    assert other.path not in paths(Page.objects.filter(wiki=wiki).search("fox"))


def test_snippet__highlights_first_match(pages):
    (page,) = [p for p in Page.objects.search("lazy") if p.path == "both"]
    assert f"the {SNIPPET_START}lazy{SNIPPET_STOP} dog" in page.snippet


def test_snippet__preserves_original_case(pages):
    (page,) = [p for p in Page.objects.search("QUICK") if p.path == "both"]
    assert f"{SNIPPET_START}quick{SNIPPET_STOP}" in page.snippet


@plain_search_only
def test_snippet__earliest_of_several_terms_is_highlighted(pages):
    (page,) = Page.objects.search("dog quick")
    assert f"{SNIPPET_START}quick{SNIPPET_STOP}" in page.snippet
    assert f"{SNIPPET_START}dog{SNIPPET_STOP}" not in page.snippet


def test_snippet__match_in_title_only__start_of_content(pages):
    (page,) = [p for p in Page.objects.search("hunting") if p.path == "title"]
    assert page.snippet == "Unrelated"
    assert SNIPPET_START not in page.snippet


@plain_search_only
def test_snippet__long_content__snippet_is_trimmed(wiki):
    content = "x" * 300 + " needle " + "y" * 300
    baker.make(Page, wiki=wiki, path="long", title="Long", content=content)
    (page,) = Page.objects.search("needle")
    assert page.snippet.startswith("...")
    assert page.snippet.endswith("...")
    assert f"{SNIPPET_START}needle{SNIPPET_STOP}" in page.snippet
    assert len(page.snippet) < 300


@plain_search_only
def test_snippet__long_content_no_content_match__truncated(wiki):
    baker.make(Page, wiki=wiki, path="long", title="Needle", content="z" * 500)
    (page,) = Page.objects.search("needle")
    assert page.snippet == "z" * 200 + "..."


def test_search__ordered__title_matches_first_then_path(wiki):
    baker.make(Page, wiki=wiki, path="a", title="Other", content="fox")
    baker.make(Page, wiki=wiki, path="z", title="Fox", content="x")
    baker.make(Page, wiki=wiki, path="b", title="Other", content="fox")
    assert [p.path for p in Page.objects.search("fox")] == ["z", "a", "b"]


@plain_search_only
def test_search__sliced__summaries_only_built_for_rows_returned(wiki, monkeypatch):
    for i in range(5):
        baker.make(Page, wiki=wiki, path=f"p{i}", title="T", content="fox")
    built = []
    original = Page.get_search_snippet
    monkeypatch.setattr(
        Page,
        "get_search_snippet",
        lambda self, terms: built.append(self.path) or original(self, terms),
    )
    results = list(Page.objects.search("fox")[1:3])
    assert [p.path for p in results] == ["p1", "p2"]
    assert built == ["p1", "p2"]
    assert all(SNIPPET_START in p.snippet for p in results)


#
# SearchResults
#


def test_results__is_sequence_of_pages__len_bool_iter_index(pages):
    results = Page.objects.search("fox")
    assert len(results) == 2
    assert bool(results)
    assert [p.path for p in results] == ["title", "both"]
    assert results[0].path == results.queryset[0].path
    assert results[0].snippet is not None


def test_results__no_match__falsy_and_empty(pages):
    results = Page.objects.search("zebra")
    assert not results
    assert len(results) == 0
    assert list(results) == []


def test_results__len__does_not_load_pages(pages, django_assert_num_queries):
    results = Page.objects.search("fox")
    with django_assert_num_queries(1):
        assert len(results) == 2
        assert len(results) == 2


def test_results__queryset__can_be_refined_then_given_snippets(wiki, pages):
    results = (
        Page.objects.search("fox").queryset.filter(path="both").add_snippets("fox")
    )
    (page,) = results
    assert f"{SNIPPET_START}fox{SNIPPET_STOP}" in page.snippet


@plain_search_only
def test_search__no_snippets__returns_plain_queryset(wiki, pages):
    results = Page.objects.search("fox", snippets=False)
    assert isinstance(results, models.QuerySet)
    assert [p.path for p in results] == ["title", "both"]
    assert not hasattr(results[0], "snippet")


def test_search__no_snippets__empty_query__returns_empty_queryset(wiki, pages):
    results = Page.objects.search("  ", snippets=False)
    assert isinstance(results, models.QuerySet)
    assert list(results) == []


def test_add_snippets__without_query__no_snippets_added(wiki, pages):
    (page,) = Page.objects.filter(path="both").add_snippets()
    assert not hasattr(page, "snippet")


# Search the rendered text, not the markup


def make_page(wiki, path="p", **kwargs):
    return Page.objects.create(wiki=wiki, path=path, **kwargs)


def test_search_text__rendered_without_markup(wiki):
    page = make_page(
        wiki,
        title="P",
        content="Some **bold** text with a [link](https://example.com/)",
        markup_engine="markdown",
    )
    page.refresh_from_db()
    assert "bold" in page.search_text
    assert "*" not in page.search_text
    assert "https://example.com" not in page.search_text
    assert "link" in page.search_text


def test_search_text__link_target_not_searchable(wiki):
    page = make_page(
        wiki,
        title="P",
        content="[Click here](https://example.com/secret-path)",
        markup_engine="markdown",
    )
    assert list(Page.objects.search("click", snippets=False)) == [page]
    assert list(Page.objects.search("secret-path", snippets=False)) == []


def test_search_text__snippet_uses_rendered_text(wiki):
    page = make_page(
        wiki, title="P", content="Some **bold** needle here", markup_engine="markdown"
    )
    result = list(Page.objects.search("needle"))[0]
    assert result == page
    assert "**" not in result.snippet


def test_search_text__excludes_index_listings(wiki):
    parent = make_page(wiki, path="parent", title="Parent", content="[[index:]]")
    make_page(wiki, path="parent/child", title="Uniquechild")
    parent.update_cache()
    parent.refresh_from_db()
    assert "Uniquechild" in str(parent.render_content(AnonymousUser()))
    assert "Uniquechild" not in parent.search_text
