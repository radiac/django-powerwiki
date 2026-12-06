"""
The HTML engine takes HTML as the page content
"""

from django.contrib.auth.models import AnonymousUser
from model_bakery import baker

from django_powerwiki.markup.html import Html
from django_powerwiki.models import Page


def test_label():
    assert Html.label == "HTML"


def test_to_html__is_the_content():
    html = "<p>Hello <b>world</b></p>"
    assert Html(wiki=None, page=None).to_html(html, user=None) == html


def test_page__renders_html(wiki):
    page = baker.make(
        Page, wiki=wiki, markup_engine="html", content="<p>Hi <i>x</i></p>"
    )
    assert str(page.render_content(AnonymousUser())) == "<p>Hi <i>x</i></p>"


def test_page__wiki_links_resolve(wiki):
    target = baker.make(Page, wiki=wiki, path="target")
    page = baker.make(
        Page, wiki=wiki, markup_engine="html", content='<a href="wiki:target">go</a>'
    )
    html = str(page.render_content(AnonymousUser()))
    assert 'href="/wiki/slug/target/"' in html
    assert list(page.links.all()) == [target]


def test_page__is_sanitised(wiki):
    page = baker.make(
        Page,
        wiki=wiki,
        markup_engine="html",
        content='<p onclick="x()">Hi</p><script>alert(1)</script>',
    )
    html = str(page.render_content(AnonymousUser()))
    assert "<script" not in html
    assert "onclick" not in html
    assert "alert" not in html
    assert "Hi" in html
