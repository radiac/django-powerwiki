"""
Page search without Postgres: every term must match the title or content, and each
result gets a summary with the first match highlighted
"""

import pytest
from model_bakery import baker

from powerwiki.models import HEADLINE_START, HEADLINE_STOP, Page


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
        Page, wiki=baker.make("powerwiki.Wiki", slug="other"), title="Fox"
    )
    assert paths(Page.objects.filter(wiki=wiki).search("fox")) == {"both", "title"}
    assert other.path not in paths(Page.objects.filter(wiki=wiki).search("fox"))


def test_summary__highlights_first_match(pages):
    (page,) = [p for p in Page.objects.search("lazy") if p.path == "both"]
    assert f"the {HEADLINE_START}lazy{HEADLINE_STOP} dog" in page.summary


def test_summary__preserves_original_case(pages):
    (page,) = [p for p in Page.objects.search("QUICK") if p.path == "both"]
    assert f"{HEADLINE_START}quick{HEADLINE_STOP}" in page.summary


def test_summary__earliest_of_several_terms_is_highlighted(pages):
    (page,) = Page.objects.search("dog quick")
    assert f"{HEADLINE_START}quick{HEADLINE_STOP}" in page.summary
    assert f"{HEADLINE_START}dog{HEADLINE_STOP}" not in page.summary


def test_summary__match_in_title_only__start_of_content(pages):
    (page,) = [p for p in Page.objects.search("hunting") if p.path == "title"]
    assert page.summary == "Unrelated"
    assert HEADLINE_START not in page.summary


def test_summary__long_content__snippet_is_trimmed(wiki):
    content = "x" * 300 + " needle " + "y" * 300
    baker.make(Page, wiki=wiki, path="long", title="Long", content=content)
    (page,) = Page.objects.search("needle")
    assert page.summary.startswith("...")
    assert page.summary.endswith("...")
    assert f"{HEADLINE_START}needle{HEADLINE_STOP}" in page.summary
    assert len(page.summary) < 300


def test_summary__long_content_no_content_match__truncated(wiki):
    baker.make(Page, wiki=wiki, path="long", title="Needle", content="z" * 500)
    (page,) = Page.objects.search("needle")
    assert page.summary == "z" * 200 + "..."
