import pytest
from django.urls import reverse

from django_powerwiki.models import Page


@pytest.fixture
def editable_wiki(wiki):
    wiki.perm_read = 0  # public
    wiki.perm_edit = 0  # public
    wiki.save()
    return wiki


def edit_url(wiki, path):
    return reverse("powerwiki:page-edit", args=[wiki.slug, path])


def post(client, wiki, path, content):
    return client.post(
        edit_url(wiki, path),
        {
            "wiki": wiki.pk,
            "path": path,
            "title": "Title",
            "content": content,
            "markup_engine": wiki.markup_engine,
        },
    )


def test_save__new_page__created(client, editable_wiki):
    response = post(client, editable_wiki, "new", "Hello")
    assert response.status_code == 302
    assert Page.objects.get(wiki=editable_wiki, path="new").content == "Hello"


def test_save__existing_page__updated(client, editable_wiki):
    Page.objects.create(wiki=editable_wiki, path="page", title="Title", content="Old")
    response = post(client, editable_wiki, "page", "New")
    assert response.status_code == 302
    assert Page.objects.get(wiki=editable_wiki, path="page").content == "New"


def test_save__empty_content__existing_page__deleted(client, editable_wiki):
    Page.objects.create(wiki=editable_wiki, path="page", title="Title", content="Old")
    response = post(client, editable_wiki, "page", "  ")
    assert response.status_code == 302
    assert not Page.objects.filter(wiki=editable_wiki, path="page").exists()


def test_save__empty_content__new_page__nothing_created(client, editable_wiki):
    response = post(client, editable_wiki, "new", "  ")
    assert response.status_code == 302
    assert not Page.objects.filter(wiki=editable_wiki, path="new").exists()
