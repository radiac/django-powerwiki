"""
Tag hooks: hook_parsed, hook_html and hook_rendered
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from django.utils.html import format_html

from django_powerwiki.api import actions
from django_powerwiki.html import process
from django_powerwiki.markup.md import Markdown
from django_powerwiki.models import Page
from django_powerwiki.tags import RenderContext, Tag, TagError


def make_page(wiki, content, engine="markdown"):
    return Page(wiki=wiki, path="p", title="P", content=content, markup_engine=engine)


def render(page, **kwargs):
    return str(page.render_content(AnonymousUser(), **kwargs))


def test_hooks__prefetch_once_and_share_state_with_render(wiki, clean_registry):
    calls = []

    class Fetch(Tag):
        name = "fetch"

        @classmethod
        def hook_parsed(cls, parsed, context, cache):
            tags = [p for p in parsed if isinstance(p, cls)]
            calls.append([t.param for t in tags])
            context.state["fetch:names"] = {t.param: t.param.upper() for t in tags}

        def render(self, context, cache=False):
            return context.state["fetch:names"][self.param]

    page = make_page(wiki, "[[fetch:a]] and [[fetch:b]] and [[fetch:a]]")
    assert render(page) == "<p>A and B and A</p>"
    assert calls == [["a", "b", "a"]]


def test_hooks__called_for_classes_not_on_the_page(wiki, clean_registry):
    seen = []

    class Absent(Tag):
        name = "absent"

        @classmethod
        def hook_parsed(cls, parsed, context, cache):
            seen.append(("parsed", cache))

        @classmethod
        def hook_html(cls, soup, context, cache):
            seen.append(("html", cache))

        @classmethod
        def hook_rendered(cls, content, context, cache):
            seen.append(("rendered", cache))

    render(make_page(wiki, "Nothing here"))
    render(make_page(wiki, "Nothing here"), cache=True)
    assert seen == [
        ("parsed", False),
        ("html", False),
        ("rendered", False),
        ("parsed", True),
        ("html", True),
        ("rendered", True),
    ]


def test_hooks__can_rewrite_the_list(wiki, clean_registry):
    class Rewrite(Tag):
        name = "rewrite"

        @classmethod
        def hook_parsed(cls, parsed, context, cache):
            return [p.upper() if isinstance(p, str) else p for p in parsed]

    assert "HELLO" in render(make_page(wiki, "hello"))


def test_hooks__can_change_the_soup(wiki, clean_registry):
    class Soup(Tag):
        name = "soup"

        @classmethod
        def hook_html(cls, soup, context, cache):
            for tag in soup.find_all("p"):
                tag.name = "div"
            return soup

    assert render(make_page(wiki, "hello")) == "<div>hello</div>"


def test_hooks__can_change_the_rendered_content(wiki, clean_registry):
    class Done(Tag):
        name = "done"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            return content + "<!-- done -->"

    assert render(make_page(wiki, "hello")).endswith("<!-- done -->")


def test_hooks__none_keeps_the_value(wiki, clean_registry):
    class Quiet(Tag):
        name = "quiet"

        @classmethod
        def hook_parsed(cls, parsed, context, cache):
            return None

        @classmethod
        def hook_html(cls, soup, context, cache):
            return None

        @classmethod
        def hook_rendered(cls, content, context, cache):
            return None

    assert render(make_page(wiki, "hello")) == "<p>hello</p>"


def test_hooks__run_in_order_and_chain(wiki, clean_registry):
    class First(Tag):
        name = "first"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            return content + "1"

    class Second(Tag):
        name = "second"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            return content + "2"

    assert render(make_page(wiki, "x")).endswith("12")


def test_hooks__state_can_be_passed_in(wiki, clean_registry):
    class Remember(Tag):
        name = "remember"

        @classmethod
        def hook_parsed(cls, parsed, context, cache):
            context.state["remember:count"] = sum(isinstance(p, cls) for p in parsed)

        def render(self, context, cache=False):
            return ""

    state = {}
    render(make_page(wiki, "[[remember:]] [[remember:]]"), state=state)
    assert state == {"remember:count": 2}


def test_hooks__tag_error_shown_at_top_of_page(wiki, clean_registry):
    class Refuse(Tag):
        name = "refuse"

        @classmethod
        def hook_parsed(cls, parsed, context, cache):
            raise TagError("Not today")

    html = render(make_page(wiki, "hello"))
    assert html == '<div class="powerwiki__error">Not today</div><p>hello</p>'


def test_hooks__tag_error_raised_when_caching(wiki, clean_registry):
    class Refuse(Tag):
        name = "refuse"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            if cache:
                raise TagError("Not today")

    with pytest.raises(TagError, match="Not today"):
        render(make_page(wiki, "hello"), cache=True)


def test_hooks__other_errors_are_not_caught(wiki, clean_registry):
    class Broken(Tag):
        name = "broken"

        @classmethod
        def hook_html(cls, soup, context, cache):
            raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        render(make_page(wiki, "hello"))


def test_hooks__failed_save_rolls_back(wiki, clean_registry):
    class Save(Tag):
        name = "save"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            if cache and context.page.path == "p":
                # Pretend to write something, then refuse the page
                Page.objects.create(wiki=context.wiki, path="side", title="Side")
                raise TagError("Refused")

    page = make_page(wiki, "hello")
    with pytest.raises(TagError):
        page.save()
    assert not Page.objects.filter(wiki=wiki).exists()


def test_hooks__can_save_when_caching(wiki, clean_registry):
    class Remember(Tag):
        name = "remember"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            if cache and context.page:
                Page.objects.get_or_create(
                    wiki=context.wiki, path="log", defaults={"title": "Log"}
                )

    make_page(wiki, "hello").save()
    assert Page.objects.filter(wiki=wiki, path="log").exists()


# Params and objects


def test_params__html_entities_decoded(wiki, clean_registry):
    class Echo(Tag):
        name = "echo"

        def render(self, context, cache=False):
            return format_html("<b>{}</b>", self.param)

    html = render(make_page(wiki, '[[echo:a&b]] [[echo:"q"]]'))
    assert html == '<p><b>a&amp;b</b> <b>"q"</b></p>'


def test_context__obj_does_not_have_to_be_a_page(wiki, clean_registry):
    seen = []

    class Seen(Tag):
        name = "seen"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            seen.append((context.obj, context.page, context.wiki))

    obj = object()
    context = RenderContext(obj=obj, user=AnonymousUser())
    html = process(
        "<p>[[nope:x]] [[seen:]]</p>", None, None, AnonymousUser(), context=context
    )
    assert seen == [(obj, None, None)]
    assert "[[nope:x]]" in html


def test_context__index_needs_a_wiki(clean_registry):
    context = RenderContext(obj=object(), user=AnonymousUser())
    html = process("[[index:]]", None, None, AnonymousUser(), context=context)
    assert "An index can only be used in a wiki page" in html


# Saving


def test_save__api__tag_error_becomes_value_error(wiki, clean_registry):
    class Refuse(Tag):
        name = "refuse"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            if cache:
                raise TagError("Not today")

    page = make_page(wiki, "hello")
    with pytest.raises(ValueError, match="Not today"):
        actions.save_page(page)
    assert not Page.objects.filter(wiki=wiki).exists()


def test_save__api__other_errors_not_masked(wiki, clean_registry):
    class Broken(Tag):
        name = "broken"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            if cache:
                raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        actions.save_page(make_page(wiki, "hello"))


def test_save__view__tag_error_is_a_form_error(client, wiki, clean_registry):
    wiki.perm_read = 0
    wiki.perm_edit = 0
    wiki.save()

    class Refuse(Tag):
        name = "refuse"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            if cache:
                raise TagError("Not today")

    response = client.post(
        reverse("powerwiki:page-edit", args=[wiki.slug, "new"]),
        {
            "wiki": wiki.pk,
            "path": "new",
            "title": "Title",
            "content": "Hello",
            "markup_engine": wiki.markup_engine,
        },
    )
    assert response.status_code == 200
    assert response.context["form"].non_field_errors() == ["Not today"]
    assert not Page.objects.filter(wiki=wiki, path="new").exists()


def test_context__engine_can_render_for_another_object(clean_registry):
    seen = []

    class Owner(Tag):
        name = "owner"

        @classmethod
        def hook_rendered(cls, content, context, cache):
            seen.append((context.obj, context.page))

        def render(self, context, cache=False):
            return format_html("<i>{}</i>", context.obj)

    obj = "a todo"
    html = Markdown(wiki=None, page=None).render(
        "Do [[owner:]]", AnonymousUser(), obj=obj
    )
    assert html == "<p>Do <i>a todo</i></p>"
    assert seen == [(obj, None)]
