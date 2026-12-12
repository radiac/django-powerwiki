"""
Wiki tags: the registry, parsing, rendering and escaping
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from django_powerwiki import tags
from django_powerwiki.models import Page
from django_powerwiki.tags import (
    DEFAULT_TAG,
    ESCAPED_OPEN,
    RenderContext,
    Tag,
    TagError,
    parse,
    registry,
)


@pytest.fixture
def clean_registry():
    """Remove any tags registered by a test"""
    before = dict(registry._tags)
    yield
    registry._tags = before


# Registry


def test_builtins_registered():
    for name in ("wiki", "asset", "image", "index"):
        assert name in registry
    assert registry.get("wiki") is tags.WikiTag
    assert registry.get("nope") is None
    assert DEFAULT_TAG == "wiki"


def test_subclass_registers(clean_registry):
    class Shout(Tag):
        name = "shout"

        def render(self, context, cache=False):
            return format_html("<b>{}</b>", self.param.upper())

    assert registry.get("shout") is Shout
    assert Shout.label == "Shout"
    assert Shout.abstract is False


def test_abstract_not_registered_or_inherited(clean_registry):
    class Base(Tag):
        abstract = True

    class Concrete(Base):
        name = "concrete"

    assert registry.get("concrete") is Concrete
    assert Concrete.abstract is False
    assert Base not in list(registry)


def test_concrete_without_name_rejected(clean_registry):
    with pytest.raises(TypeError):

        class Nameless(Tag):
            pass


def test_duplicate_name_rejected(clean_registry):
    class First(Tag):
        name = "dup"

    with pytest.raises(ValueError):

        class Second(Tag):
            name = "dup"

    assert registry.get("dup") is First


def test_unregister(clean_registry):
    class Temp(Tag):
        name = "temp"

    registry.unregister("temp")
    assert "temp" not in registry


def test_custom_label_and_icon(clean_registry):
    class Person(Tag):
        name = "person"
        label = "Person"
        icon = "myapp/icons/user.svg"

    assert (Person.label, Person.icon) == ("Person", "myapp/icons/user.svg")


# Parsing


def names(parts):
    return [p if isinstance(p, str) else (p.name, p.param) for p in parts]


def test_parse__plain_text():
    assert parse("no tags here") == ["no tags here"]


def test_parse__bare_uses_default():
    assert names(parse("a [[path|label]] b")) == [
        "a ",
        ("wiki", "path|label"),
        " b",
    ]


def test_parse__schemes():
    assert names(parse("[[asset:x]][[image:y]][[index:]]")) == [
        ("asset", "x"),
        ("image", "y"),
        ("index", ""),
    ]


def test_parse__wiki_with_slug():
    assert names(parse("[[wiki:a.b:path]]")) == [("wiki", "a.b:path")]


def test_parse__empty_scheme_is_default():
    assert names(parse("[[:a:path]]")) == [("wiki", "a:path")]


def test_parse__unknown_scheme_left_as_text():
    assert parse("see [[nope:thing]] here") == ["see [[nope:thing]] here"]


def test_parse__unclosed():
    assert parse("a [[b") == ["a [[b"]


def test_parse__keeps_whitespace():
    parts = parse("  one  [[x]]  two  ")
    assert parts[0] == "  one  "
    assert parts[2] == "  two  "


def test_parse__real_tag_inside_unknown(clean_registry):
    assert names(parse("[[nope:[[x]]")) == ["[[nope:", ("wiki", "x")]


# Rendering


@pytest.fixture
def context(wiki):
    page = Page.objects.create(wiki=wiki, path="p", title="P")
    return RenderContext(page=page, user=AnonymousUser())


def test_context_wiki(context):
    assert context.wiki == context.page.wiki


def test_render__link(context):
    assert parse("[[a/b|Label]]")[0].render(context) == '<a href="wiki:a/b">Label</a>'


def test_render__link_escapes(context):
    html = parse('[[a"b|<i>]]')[0].render(context)
    assert "<i>" not in html
    assert '"b' not in html


def test_render__link_without_path_is_an_error(context):
    with pytest.raises(TagError):
        parse("[[wiki:|label]]")[0].render(context)


def test_render__image(context):
    assert parse("[[image:pic.png]]")[0].render(context) == '<img src="asset:pic.png">'


def test_render__image_label_is_an_error(context):
    with pytest.raises(TagError):
        parse("[[image:pic.png|x]]")[0].render(context)


def test_render__index_cache_is_empty(context):
    Page.objects.create(wiki=context.wiki, path="p/child", title="Child")
    tag = parse("[[index:]]")[0]
    assert "Child" in tag.render(context)
    assert tag.render(context, cache=True) == ""


def test_render_tag__error_shows_message(context):
    assert tags.render_tag(parse("[[image:x|y]]")[0], context) == (
        '<div class="powerwiki__error">An image can&#x27;t have a label</div>'
    )


def test_render_tag__error_message_escaped(context, clean_registry):
    class Bad(Tag):
        name = "bad"

        def render(self, context, cache=False):
            raise TagError("<b>no</b>")

    html = tags.render_tag(parse("[[bad:x]]")[0], context)
    assert "<b>" not in html
    assert "&lt;b&gt;no&lt;/b&gt;" in html


def test_render_tag__error_without_message(context, clean_registry):
    class Bad(Tag):
        name = "bad"

        def render(self, context, cache=False):
            raise TagError()

    html = tags.render_tag(parse("[[bad:x]]")[0], context)
    assert tags.ERROR_MESSAGE in html


def test_render_tag__crash_shows_generic_message(context, clean_registry, settings):
    settings.DEBUG = False

    class Broken(Tag):
        name = "broken"

        def render(self, context, cache=False):
            raise RuntimeError("oops secret")

    html = tags.render_tag(parse("[[broken:x]]")[0], context)
    assert tags.ERROR_MESSAGE in html
    assert "secret" not in html


def test_render_tag__crash_raised_in_debug(context, clean_registry, settings):
    class Broken(Tag):
        name = "broken"

        def render(self, context, cache=False):
            raise RuntimeError("oops")

    settings.DEBUG = True
    with pytest.raises(RuntimeError):
        tags.render_tag(parse("[[broken:x]]")[0], context)


def test_render_tag__tag_error_shown_in_debug(context, settings):
    settings.DEBUG = True
    assert "powerwiki__error" in tags.render_tag(parse("[[image:x|y]]")[0], context)


def test_render_tag__error_for_cache_is_empty(context):
    tag = parse("[[image:x|y]]")[0]
    assert tags.render_tag(tag, context, cache=True) == ""


# Pages


def render(page, **kwargs):
    return str(page.render_content(AnonymousUser(), **kwargs))


def make_page(wiki, content, engine="markdown"):
    return Page.objects.create(
        wiki=wiki, path="p", title="P", content=content, markup_engine=engine
    )


def test_page__custom_tag(wiki, clean_registry):
    class Shout(Tag):
        name = "shout"

        def render(self, context, cache=False):
            return format_html("<b>{}</b>", self.param.upper())

    page = make_page(wiki, "Say [[shout:hello]] now")
    assert "Say <b>HELLO</b> now" in render(page)


def test_page__tag_gets_cache_flag(wiki, clean_registry):
    class Flag(Tag):
        name = "flag"

        def render(self, context, cache=False):
            return "cache" if cache else "view"

    page = make_page(wiki, "[[flag:]]")
    assert "view" in render(page)
    assert "cache" in render(page, cache=True)
    page.refresh_from_db()
    assert page.search_text == "cache"


def test_page__tag_can_return_block(wiki, clean_registry):
    class Box(Tag):
        name = "box"

        def render(self, context, cache=False):
            return mark_safe("<div class='box'><p>in</p></div>")

    page = make_page(wiki, "[[box:]]", engine="html")
    assert "<div class='box'><p>in</p></div>" in render(page) or (
        '<div class="box"><p>in</p></div>' in render(page)
    )


def test_page__invalid_tag_shows_error(wiki):
    page = make_page(wiki, "[[image:x|y]] and [[nope:z]]", engine="plain")
    html = render(page)
    assert '<div class="powerwiki__error">An image can\'t have a label</div>' in html
    # An unregistered name isn't an error; it's just text
    assert "[[nope:z]]" in html


def test_page__index_not_searchable(wiki):
    Page.objects.create(wiki=wiki, path="p/child", title="Uniquechild")
    page = make_page(wiki, "Intro [[index:]]")
    assert "Uniquechild" in render(page)
    assert "Uniquechild" not in render(page, cache=True)
    page.refresh_from_db()
    assert page.search_text == "Intro"


@pytest.mark.parametrize("engine", ["markdown", "plain", "html", "restructuredtext"])
def test_page__escaped_tag_is_literal(wiki, engine):
    page = make_page(wiki, r"A [\[wiki:x]] tag", engine=engine)
    html = render(page)
    assert "[[wiki:x]]" in html
    assert "<a" not in html
    assert ESCAPED_OPEN not in html
    assert "\\" not in html.replace("\\n", "")


def test_page__escape_only_applies_to_openers(wiki):
    page = make_page(wiki, r"a \[b\] [[x]]", engine="markdown")
    html = render(page)
    assert "[b]" in html
    assert 'href="wiki:x"' in html or "/x/" in html


def test_page__data_attributes_not_allowed(wiki):
    page = make_page(wiki, '<p data-hx-post="/x">hi</p>', engine="html")
    assert "data-hx-post" not in render(page)


@pytest.mark.parametrize("name", ["wiki", "asset", "image", "index"])
def test_builtin_icons_exist(name):
    from django.contrib.staticfiles import finders

    assert finders.find(registry.get(name).icon)


def test_render_tag__plain_string_is_escaped(context, clean_registry):
    class Plain(Tag):
        name = "plain-str"

        def render(self, context, cache=False):
            return "<b>not safe</b>"

    html = tags.render_tag(Plain(""), context)
    assert html == "&lt;b&gt;not safe&lt;/b&gt;"


def test_render_tag__safe_string_is_kept(context, clean_registry):
    class Safe(Tag):
        name = "safe-str"

        def render(self, context, cache=False):
            return mark_safe("<b>safe</b>")

    assert tags.render_tag(Safe(""), context) == "<b>safe</b>"
