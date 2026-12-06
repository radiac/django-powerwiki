"""
Making links and media in rendered html absolute
"""

from django.contrib.auth.models import AnonymousUser
from model_bakery import baker

from django_powerwiki.html import make_absolute
from django_powerwiki.models import Asset, Page


BASE = "https://example.com/"


def test_make_absolute__relative_href_and_src():
    html = '<a href="/wiki/page/">x</a><img src="/media/a.png"/>'
    assert make_absolute(html, BASE) == (
        '<a href="https://example.com/wiki/page/">x</a>'
        '<img src="https://example.com/media/a.png"/>'
    )


def test_make_absolute__already_absolute__unchanged():
    html = '<a href="https://other.example.org/x/">x</a>'
    assert make_absolute(html, BASE) == html


def test_make_absolute__fragment__unchanged():
    html = '<a href="#section">x</a>'
    assert make_absolute(html, BASE) == html


def test_make_absolute__other_schemes__unchanged():
    html = '<a href="mailto:a@example.com">x</a>'
    assert make_absolute(html, BASE) == html


def test_make_absolute__no_links__unchanged():
    html = "<p>Hello <b>there</b></p>"
    assert make_absolute(html, BASE) == html


def test_make_absolute__base_with_path__keeps_site_root_paths():
    assert make_absolute('<a href="/wiki/">x</a>', "https://example.com/sub/") == (
        '<a href="https://example.com/wiki/">x</a>'
    )


def test_page_render_content__relative_by_default(wiki):
    baker.make(Page, wiki=wiki, path="other")
    page = baker.make(Page, wiki=wiki, path="page", content="[x](wiki:other)")
    html = str(page.render_content(AnonymousUser()))
    assert 'href="/wiki/slug/other/"' in html


def test_page_render_content__base_url__links_are_absolute(wiki):
    baker.make(Page, wiki=wiki, path="other")
    page = baker.make(Page, wiki=wiki, path="page", content="[x](wiki:other)")
    html = str(page.render_content(AnonymousUser(), base_url=BASE))
    assert 'href="https://example.com/wiki/slug/other/"' in html


def test_page_render_content__base_url__media_is_absolute(wiki):
    baker.make(Asset, wiki=wiki, name="pic.png", _create_files=True)
    page = baker.make(Page, wiki=wiki, path="page", content="![x](asset:pic.png)")
    html = str(page.render_content(AnonymousUser(), base_url=BASE))
    assert 'src="https://example.com/' in html
