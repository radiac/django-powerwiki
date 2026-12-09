from django.contrib.auth.models import AnonymousUser

from django_powerwiki import app_settings
from django_powerwiki.markup.md import Markdown
from django_powerwiki.markup.rest import RestructuredText
from django_powerwiki.models import Page, Wiki

MARKDOWN = "markdown"
REST = "restructuredtext"


def test_default_setting__is_markdown():
    assert app_settings.MARKUP_ENGINE_DEFAULT == MARKDOWN


def test_default_setting__is_an_available_engine():
    assert app_settings.MARKUP_ENGINE_DEFAULT in app_settings.MARKUP_ENGINES
    assert app_settings.MARKUP_ENGINE_DEFAULT == MARKDOWN


def test_new_wiki__defaults_to_markdown(db):
    wiki = Wiki.objects.create(title="Wiki", slug_part="wiki")
    wiki.refresh_from_db()
    assert wiki.markup_engine == MARKDOWN


def test_new_page__defaults_to_markdown(wiki):
    page = Page.objects.create(wiki=wiki, path="page", title="Page")
    page.refresh_from_db()
    assert page.markup_engine == MARKDOWN


def test_explicit_engine__is_kept(db):
    wiki = Wiki.objects.create(title="Wiki", slug_part="wiki", markup_engine=REST)
    page = Page.objects.create(wiki=wiki, path="page", title="Page", markup_engine=REST)
    wiki.refresh_from_db()
    page.refresh_from_db()
    assert wiki.markup_engine == REST
    assert page.markup_engine == REST


def test_default_page__renders_as_markdown(wiki):
    page = Page.objects.create(wiki=wiki, path="page", title="Page", content="# Hi")
    assert "<h1>Hi</h1>" in str(page.render_content(AnonymousUser()))


def test_engine_labels():
    assert Markdown.label == "Markdown"
    assert RestructuredText.label == "reStructuredText"
