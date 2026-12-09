"""
Backlinks shown on a page
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Page, Wiki, WikiUserPermission


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki, slug_part="slug", title="Wiki", perm_read=constants.PERM_PUBLIC
    )


@pytest.fixture
def target(wiki):
    return baker.make(Page, wiki=wiki, path="target", title="Target", content="Hi")


def show(client, page):
    return client.get(page.get_absolute_url()).content.decode()


def test_backlinks__none__no_block(client, target):
    assert "powerwiki__backlinks" not in show(client, target)


def test_backlinks__one__listed(client, wiki, target):
    baker.make(Page, wiki=wiki, path="src", title="Source", content="[x](wiki:target)")
    html = show(client, target)
    assert "powerwiki__backlinks" in html
    assert "1 page links here" in html
    assert 'href="/wiki/slug/src/"' in html
    assert ">Source<" in html


def test_backlinks__several__plural_and_ordered(client, wiki, target):
    for path in ("b", "a"):
        baker.make(
            Page, wiki=wiki, path=path, title=path.upper(), content="[x](wiki:target)"
        )
    html = show(client, target)
    assert "2 pages link here" in html
    assert html.index(">A<") < html.index(">B<")


def test_backlinks__titles_escaped(client, wiki, target):
    baker.make(
        Page,
        wiki=wiki,
        path="src",
        title="<script>alert(1)</script>",
        content="[x](wiki:target)",
    )
    html = show(client, target)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_backlinks__from_other_readable_wiki__prefixed_with_wiki_title(client, target):
    other = baker.make(
        Wiki, slug_part="other", title="Other Wiki", perm_read=constants.PERM_PUBLIC
    )
    baker.make(
        Page, wiki=other, path="src", title="Source", content="[x](wiki:slug:target)"
    )
    assert "Other Wiki: Source" in show(client, target)


def test_backlinks__from_unreadable_wiki__hidden(client, target):
    secret = baker.make(
        Wiki, slug_part="secret", title="Secret", perm_read=constants.PERM_SU
    )
    baker.make(
        Page,
        wiki=secret,
        path="src",
        title="Hidden Plans",
        content="[x](wiki:slug:target)",
    )
    html = show(client, target)
    assert "Hidden Plans" not in html
    assert "powerwiki__backlinks" not in html


def test_backlinks__from_wiki_user_can_read__shown(client, target):
    secret = baker.make(
        Wiki, slug_part="secret", title="Secret", perm_read=constants.PERM_SU
    )
    baker.make(
        Page,
        wiki=secret,
        path="src",
        title="Hidden Plans",
        content="[x](wiki:slug:target)",
    )
    user = baker.make(get_user_model())
    baker.make(WikiUserPermission, wiki=secret, user=user)
    client.force_login(user)
    assert "Secret: Hidden Plans" in show(client, target)


def test_backlinks__only_counts_readable(client, wiki, target):
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=secret, path="s", content="[x](wiki:slug:target)")
    baker.make(Page, wiki=wiki, path="p", title="Public", content="[x](wiki:target)")
    assert "1 page links here" in show(client, target)


def test_backlinks__missing_page__no_block(client, wiki):
    response = client.get(reverse("powerwiki:page", args=[wiki.slug, "nope"]))
    assert "powerwiki__backlinks" not in response.content.decode()


def test_backlinks__constant_queries(
    client, wiki, target, django_assert_max_num_queries
):
    for i in range(10):
        baker.make(Page, wiki=wiki, path=f"src-{i}", content="[x](wiki:target)")
    with django_assert_max_num_queries(10):
        client.get(target.get_absolute_url())
