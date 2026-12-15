import pytest
from django.urls import include, path, reverse

from django_powerwiki import views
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


def test_save__single_wiki_with_relative_link__created(client, editable_wiki, settings):
    wiki_kwargs = {"wiki_slug": editable_wiki.slug}
    wiki_patterns = [
        path("", views.page, wiki_kwargs, name="page"),
        path("<path:page_path>/_edit/", views.page_edit, wiki_kwargs, name="page-edit"),
        path("<path:page_path>/", views.page, wiki_kwargs, name="page"),
    ]

    class SingleWikiUrls:
        urlpatterns = [path("wiki/", include((wiki_patterns, "powerwiki")))]

    settings.POWERWIKI_SINGLE_MODE = True
    settings.POWERWIKI_SINGLE_SLUG = editable_wiki.slug
    settings.ROOT_URLCONF = SingleWikiUrls

    response = client.post(
        reverse("powerwiki:page-edit", kwargs={"page_path": "new"}),
        {
            "wiki": editable_wiki.pk,
            "path": "new",
            "title": "Title",
            "content": "[Other page](other)",
            "markup_engine": "markdown",
        },
    )

    assert response.status_code == 302
    page = Page.objects.get(wiki=editable_wiki, path="new")
    assert page.refs == [f"{editable_wiki.slug}:other"]
    assert page.search_text == "Other page"


def test_save__cache_failure__rolls_back_page(editable_wiki, monkeypatch):
    page = Page.objects.create(
        wiki=editable_wiki, path="page", title="Title", content="Old"
    )
    update_cache = Page.update_cache

    def fail_after_cache_update(self):
        update_cache(self)
        raise RuntimeError("Cache update failed")

    monkeypatch.setattr(Page, "update_cache", fail_after_cache_update)

    page.content = "New"
    with pytest.raises(RuntimeError, match="Cache update failed"):
        page.save()

    page.refresh_from_db()
    assert page.content == "Old"
    assert page.search_text == "Old"
