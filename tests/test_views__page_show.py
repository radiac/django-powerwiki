import pytest
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import app_settings
from django_powerwiki.models import Page


@pytest.fixture
def public_wiki(wiki):
    wiki.perm_read = 0  # public
    wiki.save()
    return wiki


def show(client, wiki, path=None):
    args = [wiki.slug] + ([path] if path else [])
    return client.get(reverse("powerwiki:page", args=args))


def test_show__existing_page__200(client, public_wiki):
    baker.make(Page, wiki=public_wiki, path="here", title="Here", content="Hello")
    response = show(client, public_wiki, "here")
    assert response.status_code == 200
    assert "Hello" in response.content.decode()


def test_show__missing_page__404_with_create_prompt(client, public_wiki):
    response = show(client, public_wiki, "missing")
    assert response.status_code == 404
    assert "This page does not exist yet." in response.content.decode()
    assert "powerwiki__index" not in response.content.decode()


def test_show__missing_page_with_children__lists_children(client, public_wiki):
    baker.make(Page, wiki=public_wiki, path="section/one", title="Child One")
    baker.make(Page, wiki=public_wiki, path="section/two", title="Child Two")
    response = show(client, public_wiki, "section")
    html = response.content.decode()
    assert response.status_code == 404
    assert 'class="powerwiki__index"' in html
    assert "Child One" in html and "Child Two" in html
    assert "This page does not exist yet." not in html


def test_show__missing_front_page__lists_top_level_pages(client, public_wiki):
    baker.make(Page, wiki=public_wiki, path="top", title="Top Level")
    baker.make(Page, wiki=public_wiki, path="top/sub", title="Not Top Level")
    assert app_settings.FRONT_PATH not in ("top", "top/sub")
    response = show(client, public_wiki)
    html = response.content.decode()
    assert response.status_code == 404
    assert "Top Level" in html
    assert "Not Top Level" not in html
