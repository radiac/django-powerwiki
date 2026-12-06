"""
Rendered html is sanitised, whatever the markup engine, before we process it
"""

import re

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ImproperlyConfigured
from model_bakery import baker

from django_powerwiki import app_settings, constants
from django_powerwiki.markup.loader import get_engine
from django_powerwiki.models import Page


ENGINES = ["markdown", "restructuredtext", "html", "plain"]

HOSTILE_HTML = [
    "<script>alert(1)</script>",
    "<script src=https://evil.example/x.js></script>",
    "<img src=x onerror=alert(1)>",
    '<a href="javascript:alert(1)">x</a>',
    '<a href=" JaVaScRiPt:alert(1)">x</a>',
    "<p onclick=alert(1)>x</p>",
    '<p style="position:fixed;top:0">x</p>',
    "<iframe src=https://evil.example></iframe>",
    "<object data=x></object>",
    "<embed src=x>",
    '<form action="https://evil.example"><input name=x></form>',
    "<svg onload=alert(1)></svg>",
    "<style>body{display:none}</style>",
    '<meta http-equiv="refresh" content="0;url=https://evil.example">',
    '<base href="https://evil.example/">',
    '<a href="data:text/html;base64,PHNjcmlwdD4=">x</a>',
]
BAD = [
    "<script",
    "alert(1)",
    "onerror",
    "onclick",
    "onload",
    "javascript:",
    "style=",
    "<iframe",
    "<object",
    "<embed",
    "<form",
    "<input",
    "<svg",
    "<style",
    "<meta",
    "<base",
    "data:text",
]


def render(wiki, engine, content):
    page = baker.make(Page, wiki=wiki, markup_engine=engine, content=content)
    return str(page.render_content(AnonymousUser()))


@pytest.mark.parametrize("engine", ["markdown", "html"])
@pytest.mark.parametrize("payload", HOSTILE_HTML)
def test_hostile_html__removed(wiki, engine, payload):
    html = render(wiki, engine, f"before\n\n{payload}\n\nafter")
    for bad in BAD:
        assert bad not in html.lower(), (bad, html)
    assert "before" in html
    assert "after" in html


def test_markdown__javascript_link__removed(wiki):
    html = render(wiki, "markdown", "[x](javascript:alert(1))")
    assert "javascript:" not in html
    assert "x" in html


def test_restructuredtext__javascript_link__removed(wiki):
    html = render(wiki, "restructuredtext", "`x <javascript:alert(1)>`_")
    assert "javascript:" not in html


def test_restructuredtext__raw_html__not_rendered(wiki):
    html = render(
        wiki, "restructuredtext", ".. raw:: html\n\n   <script>alert(1)</script>\n"
    )
    # What is left is the escaped text of the directive in an error message
    assert "<script" not in html
    assert "<b>" not in render(wiki, "restructuredtext", ".. raw:: html\n\n   <b>x</b>")


def test_plain__escaped(wiki):
    html = render(wiki, "plain", "<script>alert(1)</script>")
    assert "<script" not in html
    assert "&lt;script&gt;" in html


def test_style_attribute__removed_but_style_tags_kept(wiki):
    html = render(
        wiki, "html", '<p style="color:red"><b>bold</b> <i>it</i> <em>e</em></p>'
    )
    assert "style=" not in html
    for tag in ("<b>", "<i>", "<em>"):
        assert tag in html


def test_data_attributes__removed(wiki):
    html = render(wiki, "html", '<p data-x="1" data-edit="/wiki/slug/x/_edit/">x</p>')
    assert "data-x" not in html
    assert "data-edit" not in html


def test_forged_link_marker__not_tracked(wiki):
    """
    Pages are tracked from the markers we add when resolving links, so authors mustn't be
    able to add their own
    """
    baker.make(Page, wiki=wiki, path="target")
    page = baker.make(
        Page,
        wiki=wiki,
        path="page",
        markup_engine="html",
        content=(
            '<a class="powerwiki__wiki" data-edit="/wiki/slug/target/_edit/" '
            'href="/x/">x</a>'
        ),
    )
    assert list(page.links.all()) == []
    assert page.refs == []


def test_forged_asset_marker__not_tracked(wiki, asset):
    page = baker.make(
        Page,
        wiki=wiki,
        path="page",
        markup_engine="html",
        content=(
            '<img class="powerwiki__asset" '
            'data-edit="/wiki/slug/_asset/image/_edit/" src="/x.png">'
        ),
    )
    assert list(page.assets.all()) == []


def test_link_schemes__survive(wiki):
    baker.make(Page, wiki=wiki, path="target")
    html = render(
        wiki,
        "markdown",
        "[a](wiki:target) [b](https://example.com/) [c](mailto:a@example.com)",
    )
    assert 'href="/wiki/slug/target/"' in html
    assert 'href="https://example.com/"' in html
    assert 'href="mailto:a@example.com"' in html


def test_asset_scheme__survives(wiki, asset):
    html = render(wiki, "markdown", "![x](asset:image) [y](asset:image)")
    assert 'class="powerwiki__asset"' in html
    assert "data-edit" in html


def test_process_attributes__survive(wiki):
    html = render(wiki, "markdown", "[a](wiki:nowhere)")
    assert 'class="powerwiki__wiki"' in html
    assert "data-edit" in html
    assert "data-missing" in html


def test_index_tag__survives(wiki):
    baker.make(Page, wiki=wiki, path="parent/child", title="Child")
    page = baker.make(Page, wiki=wiki, path="parent", content="[[index:]]")
    html = str(page.render_content(AnonymousUser()))
    assert 'class="powerwiki__index"' in html
    assert "Child" in html


# Presentation attributes which only matter alongside a border, and which we drop
IGNORED_ATTRIBUTES = ["rel", "frame", "rules", "valign"]


def normalise(html):
    """
    Parse to compare html ignoring what we expect the sanitiser to change:

    * the rel attribute it adds to links, and some table presentation attributes
    * a newline directly after <pre>, which browsers ignore
    """
    html = re.sub(r"(<pre[^>]*>)\n", r"\1", html)
    soup = BeautifulSoup(html, "html.parser")
    for attribute in IGNORED_ATTRIBUTES:
        for tag in soup.find_all(attrs={attribute: True}):
            del tag[attribute]
    return str(soup)


MARKDOWN_DOC = """\
# Title

Intro with *em*, **strong**, `code` and a [link](https://example.com/).

## Lists

* one
* two

1. first
2. second

> A quote

| Left | Centre | Right |
|:-----|:------:|------:|
| a    | b      | c     |

```python
print("hi")
```

Term
:   Definition

Footnote[^1]

[^1]: The note.

---

![alt](https://example.com/x.png)
"""

RST_DOC = """\
Title
=====

Intro with *em*, **strong**, ``code`` and a `link <https://example.com/>`_.

Section
-------

* one
* two

1. first
2. second

    A quote

+-----+-----+
| a   | b   |
+-----+-----+
| c   | d   |
+-----+-----+

.. code-block:: python

   print("hi")

term
    Definition

Footnote [1]_

.. [1] The note.

.. image:: https://example.com/x.png
   :alt: alt
"""


@pytest.mark.parametrize(
    "engine,content", [("markdown", MARKDOWN_DOC), ("restructuredtext", RST_DOC)]
)
def test_normal_documents__unchanged(wiki, engine, content):
    engine = get_engine(engine)(wiki=wiki, page=None)
    raw = engine.to_html(content, user=None)
    assert normalise(engine.sanitise(raw, user=None)) == normalise(raw)


def test_rst_table_layout__kept(wiki):
    html = render(wiki, "restructuredtext", RST_DOC)
    assert 'border="1"' in html
    assert 'width="50%"' in html


def test_table_alignment__kept(wiki):
    html = render(wiki, "markdown", "| a | b |\n|:-:|--:|\n| 1 | 2 |\n")
    assert "center" in html
    assert "right" in html
    assert "style=" not in html


# POWERWIKI_ALLOWED_HTML


def test_setting__default_is_strict():
    allowed = app_settings.ALLOWED_HTML
    assert "script" not in allowed["tags"]
    assert "style" not in allowed["tags"]
    assert "style" not in allowed["attributes"]["*"]
    assert not any(a.startswith("data-") for a in allowed["attributes"]["*"])
    assert "javascript" not in allowed["url_schemes"]


def test_setting__custom_dict_is_used(wiki, settings):
    settings.POWERWIKI_ALLOWED_HTML = {
        "tags": {"p", "b"},
        "attributes": {},
        "url_schemes": {"https"},
    }
    html = render(wiki, "html", "<p><b>bold</b> <i>italic</i> <u>under</u></p>")
    assert "<b>bold</b>" in html
    assert "<i>" not in html
    assert "<u>" not in html
    assert "italic" in html


def test_setting__extend_the_defaults(wiki, settings):
    settings.POWERWIKI_ALLOWED_HTML = {
        **constants.ALLOWED_HTML_DEFAULT,
        "tags": constants.ALLOWED_HTML_DEFAULT["tags"] | {"video"},
    }
    html = render(wiki, "html", "<video>x</video>")
    assert "<video>" in html


@pytest.mark.parametrize("value", [True, False, "yes", ["p"], 1])
def test_setting__invalid__raises(settings, value):
    settings.POWERWIKI_ALLOWED_HTML = value
    with pytest.raises(ImproperlyConfigured, match="POWERWIKI_ALLOWED_HTML"):
        app_settings.ALLOWED_HTML
