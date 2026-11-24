import re

import pytest
from django.urls import reverse

from powerwiki.models import Page


@pytest.fixture
def searchable(wiki):
    wiki.perm_read = 0  # public
    wiki.save()
    Page.objects.create(
        wiki=wiki, path="parent/child", title="Child", content="Findable content"
    )
    return wiki


def results_breadcrumbs(html):
    """The breadcrumb lists shown inside search results"""
    return re.findall(
        r'<li>\s*<div class="title">.*?<ul class="powerwiki__breadcrumbs">(.*?)</ul>',
        html,
        flags=re.DOTALL,
    )


def test_search_all__result_breadcrumb__last_item_is_link(client, searchable):
    response = client.get(reverse("powerwiki:search"), {"q": "findable"})
    assert response.status_code == 200
    (crumbs,) = results_breadcrumbs(response.content.decode())
    items = re.findall(r"<li>(.*?)</li>", crumbs, flags=re.DOTALL)
    assert items
    assert all("<a " in item for item in items)
    assert "/parent/child/" in items[-1]


def test_show__breadcrumb__last_item_is_not_link(client, searchable):
    response = client.get(
        reverse("powerwiki:page", args=[searchable.slug, "parent/child"])
    )
    html = response.content.decode()
    crumbs = re.search(
        r'<ul class="powerwiki__breadcrumbs">(.*?)</ul>', html, flags=re.DOTALL
    ).group(1)
    items = re.findall(r"<li>(.*?)</li>", crumbs, flags=re.DOTALL)
    assert "<a " not in items[-1]


def test_search_all__form__filter_is_in_details_element(client, searchable):
    response = client.get(reverse("powerwiki:search"), {"q": "findable"})
    html = response.content.decode()
    match = re.search(
        r'<details class="powerwiki__wikis_toggle">(.*?)</details>',
        html,
        flags=re.DOTALL,
    )
    assert match
    assert "<summary" in match.group(1)
    assert "id_active_wikis" in match.group(1)
    assert "id_archived_wikis" in match.group(1)
