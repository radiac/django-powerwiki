"""
Test build_index() and the [[index:]] tag
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from model_bakery import baker

from django_powerwiki.html import build_index, process
from django_powerwiki.models import Page


@pytest.fixture
def tree(wiki):
    def make(path, title):
        return baker.make(Page, wiki=wiki, path=path, title=title)

    return {
        "a": make("a", "Alpha"),
        "a/one": make("a/one", "Two"),
        "a/two": make("a/two", "One"),
        "a/one/deep": make("a/one/deep", "Deep"),
        "b": make("b", "Beta"),
    }


def titles(html):
    from bs4 import BeautifulSoup

    return [a.get_text() for a in BeautifulSoup(html, "html.parser").find_all("a")]


def test_build_index__children_only_sorted_by_title(wiki, tree):
    html = build_index(wiki, "a", AnonymousUser())
    assert titles(html) == ["One", "Two"]
    assert 'class="powerwiki__index"' in html


def test_build_index__path_any_case(wiki, tree):
    html = build_index(wiki, "A", AnonymousUser())
    assert titles(html) == ["One", "Two"]


def test_build_index__no_children__empty_string(wiki, tree):
    assert build_index(wiki, "b", AnonymousUser()) == ""


def test_build_index__root__top_level_pages(wiki, tree):
    html = build_index(wiki, "", AnonymousUser())
    assert titles(html) == ["Alpha", "Beta"]


def test_build_index__root_of_empty_wiki__empty_string(wiki):
    assert build_index(wiki, "", AnonymousUser()) == ""


def test_process__index_tag__lists_children(wiki, tree):
    html = process(
        "<p>[[index:a]]</p>", wiki=wiki, page=tree["b"], user=AnonymousUser()
    )
    assert 'class="powerwiki__index"' in html
    assert ">One<" in html


def test_process__index_tag_without_path__uses_current_page(wiki, tree):
    html = process("<p>[[index:]]</p>", wiki=wiki, page=tree["a"], user=AnonymousUser())
    assert ">One<" in html


def test_process__index_tag__no_children__does_not_raise(wiki, tree):
    html = process(
        "<p>before [[index:]] after</p>",
        wiki=wiki,
        page=tree["b"],
        user=AnonymousUser(),
    )
    assert "before" in html and "after" in html
    assert "powerwiki__index" not in html


def test_build_index__titles_are_escaped(wiki):
    baker.make(Page, wiki=wiki, path="p/child", title="<script>alert(1)</script>")
    html = build_index(wiki, "p", AnonymousUser())
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
