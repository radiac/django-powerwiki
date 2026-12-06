"""
Engines describe themselves, for anything which has to write in them without a human
to guide it
"""

import pytest

from django_powerwiki import app_settings, constants
from django_powerwiki.markup import html as html_engine
from django_powerwiki.markup.loader import engines
from django_powerwiki.markup.md import Markdown
from django_powerwiki.markup.rest import RestructuredText


@pytest.mark.parametrize("name", list(app_settings.MARKUP_ENGINES))
def test_engine__has_description(name):
    description = engines[name].describe()
    assert description.strip()
    assert description != engines[name].label


def test_markdown__mentions_every_extension():
    """
    Adding an extension without telling anyone how to use it should fail here
    """
    mentions = {
        "abbr": "abbreviation",
        "attr_list": "attribute list",
        "def_list": "definition list",
        "fenced_code": "fenced code",
        "footnotes": "footnote",
        "md_in_html": "markdown inside html",
        "tables": "table",
    }
    assert set(mentions) == set(Markdown.extensions)
    description = Markdown.describe().lower()
    for extension, text in mentions.items():
        assert text in description, extension


def test_rest__says_what_is_disabled():
    description = RestructuredText.describe()
    assert "raw" in description
    assert "include" in description
    assert ":wiki:" in description


def test_plain__says_html_is_escaped():
    assert "escaped" in engines["plain"].describe()


def test_html__lists_allowed_tags():
    description = html_engine.Html.describe()
    for tag in ("table", "blockquote", "a"):
        assert tag in constants.ALLOWED_HTML_DEFAULT["tags"]
    assert "blockquote" in description
    tags = description.split("Allowed tags: ")[1].split(".")[0]
    assert "script" not in tags


def test_html__follows_the_setting(settings):
    settings.POWERWIKI_ALLOWED_HTML = {
        "tags": {"p", "marquee"},
        "attributes": {"marquee": {"direction"}},
        "url_schemes": {"https"},
    }
    description = html_engine.Html.describe()
    assert "marquee[direction]" in description
    assert "blockquote" not in description
