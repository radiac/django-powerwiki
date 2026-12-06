"""
Check js/css assets load correctly
"""

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from django_powerwiki.models import Page


@pytest.fixture
def wiki_page(wiki):
    # Make the wiki public-readable
    wiki.perm_read = 0
    wiki.save()
    return Page.objects.create(wiki=wiki, path="front", title="Front", content="Hi")


def find(path):
    return finders.find(f"powerwiki/{path}")


def test_show__loads_main_module_and_css(client, wiki, wiki_page):
    response = client.get(reverse("powerwiki:page", args=[wiki.slug, "front"]))
    html = response.content.decode()
    assert response.status_code == 200
    assert '<script type="module" src="/static/powerwiki/main.js">' in html
    assert 'href="/static/powerwiki/index.css"' in html
    assert 'class="powerwiki__sidebar__inner"' in html


def test_edit__loads_edit_module(client, wiki, wiki_page):
    wiki.perm_edit = 0
    wiki.save()
    response = client.get(reverse("powerwiki:page-edit", args=[wiki.slug, "front"]))
    html = response.content.decode()
    assert response.status_code == 200
    assert '<script type="module" src="/static/powerwiki/edit.js">' in html


@pytest.mark.parametrize(
    "path",
    [
        "index.css",
        "main.js",
        "show.js",
        "edit.js",
        "keys.js",
        "codemirror.js",
        "images/logo_default.svg",
    ],
)
def test_static_file_exists(path):
    assert find(path)


def test_old_webpack_bundle_gone():
    assert not find("index.js")
