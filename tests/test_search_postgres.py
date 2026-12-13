"""
Postgres full text search

Only runs against Postgres - see POWERWIKI_TEST_POSTGRES in tests/settings.py
"""

import os

import pytest
from django.apps import apps
from django.db import connection

from django_powerwiki.models import SNIPPET_START, SNIPPET_STOP, Page, Wiki


pytestmark = pytest.mark.skipif(
    not os.environ.get("POWERWIKI_TEST_POSTGRES"),
    reason="Needs Postgres - set POWERWIKI_TEST_POSTGRES",
)


@pytest.fixture
def wiki(db):
    return Wiki.objects.create(title="W", slug_part="w")


def make(wiki, path, title, content):
    return Page.objects.create(wiki=wiki, path=path, title=title, content=content)


def test_uses_postgres():
    # Without these, every test here would quietly run the plain search
    assert connection.vendor == "postgresql"
    assert apps.is_installed("django.contrib.postgres")


def test_finds_title_and_content(wiki):
    by_title = make(wiki, "a", "Giraffes", "Tall animals")
    by_content = make(wiki, "b", "Zoo", "We have giraffes here")
    make(wiki, "c", "Other", "Nothing relevant")
    found = list(Page.objects.search("giraffe", snippets=False))
    assert set(found) == {by_title, by_content}


def test_title_ranks_above_content(wiki):
    by_content = make(wiki, "b", "Zoo", "We have giraffes here")
    by_title = make(wiki, "a", "Giraffes", "Tall animals")
    assert list(Page.objects.search("giraffes", snippets=False)) == [
        by_title,
        by_content,
    ]


def test_searches_rendered_text_not_markup(wiki):
    page = Page.objects.create(
        wiki=wiki,
        path="p",
        title="P",
        content="[Click](https://example.com/secretword)",
        markup_engine="markdown",
    )
    assert list(Page.objects.search("click", snippets=False)) == [page]
    assert list(Page.objects.search("secretword", snippets=False)) == []


def test_snippet_highlights_match(wiki):
    make(wiki, "a", "A", "Some long text about giraffes in the savannah")
    result = list(Page.objects.search("giraffes"))[0]
    assert f"{SNIPPET_START}giraffes{SNIPPET_STOP}" in result.snippet
