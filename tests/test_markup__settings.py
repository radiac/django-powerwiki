"""
Markup engine settings: a dict of names to engine paths, validated when used
"""

import pytest
from django.core.exceptions import ImproperlyConfigured

from django_powerwiki import app_settings
from django_powerwiki.markup import loader
from django_powerwiki.markup.base import MarkupEngine
from django_powerwiki.markup.html import Html
from django_powerwiki.markup.md import Markdown
from django_powerwiki.markup.plain import PlainText
from django_powerwiki.markup.rest import RestructuredText


class Shout(MarkupEngine):
    label = "Shout"

    def to_html(self, raw, user):
        return f"<p>{raw.upper()}</p>"


SHOUT = "tests.test_markup__settings.Shout"


@pytest.fixture
def engines():
    """
    Restore the loaded engines after a test changes them
    """
    before = dict(loader.engines)
    yield
    loader.engines.clear()
    loader.engines.update(before)


def test_engines__default_is_a_dict_of_names():
    assert app_settings.MARKUP_ENGINES == {
        "markdown": "django_powerwiki.markup.md.Markdown",
        "restructuredtext": "django_powerwiki.markup.rest.RestructuredText",
        "plain": "django_powerwiki.markup.plain.PlainText",
        "html": "django_powerwiki.markup.html.Html",
    }


def test_engines__default_engine_is_markdown():
    assert app_settings.MARKUP_ENGINE_DEFAULT == "markdown"


@pytest.mark.parametrize(
    "value",
    [
        ["django_powerwiki.markup.md.Markdown"],
        ("django_powerwiki.markup.md.Markdown",),
        "django_powerwiki.markup.md.Markdown",
        True,
    ],
)
def test_engines__not_a_dict__raises(settings, value):
    settings.POWERWIKI_MARKUP_ENGINES = value
    with pytest.raises(ImproperlyConfigured, match="POWERWIKI_MARKUP_ENGINES"):
        app_settings.MARKUP_ENGINES


def test_engines__empty__raises(settings):
    settings.POWERWIKI_MARKUP_ENGINES = {}
    with pytest.raises(ImproperlyConfigured, match="POWERWIKI_MARKUP_ENGINES"):
        app_settings.MARKUP_ENGINES


def test_engines__default_not_in_engines__raises(settings):
    settings.POWERWIKI_MARKUP_ENGINES = {
        "plain": "django_powerwiki.markup.plain.PlainText"
    }
    with pytest.raises(ImproperlyConfigured, match="POWERWIKI_MARKUP_ENGINE_DEFAULT"):
        app_settings.MARKUP_ENGINE_DEFAULT


def test_engines__default_given_as_a_path__raises(settings):
    """The old style isn't accepted - the default is a name"""
    settings.POWERWIKI_MARKUP_ENGINE_DEFAULT = "django_powerwiki.markup.md.Markdown"
    with pytest.raises(ImproperlyConfigured, match="POWERWIKI_MARKUP_ENGINE_DEFAULT"):
        app_settings.MARKUP_ENGINE_DEFAULT


def test_engines__custom_default(settings):
    settings.POWERWIKI_MARKUP_ENGINES = {
        "shout": SHOUT,
        "markdown": "django_powerwiki.markup.md.Markdown",
    }
    settings.POWERWIKI_MARKUP_ENGINE_DEFAULT = "shout"
    assert app_settings.MARKUP_ENGINE_DEFAULT == "shout"


def test_loader__loads_engines_by_name():
    assert loader.get_engine("markdown") is Markdown
    assert loader.get_engine("restructuredtext") is RestructuredText
    assert loader.get_engine("plain") is PlainText
    assert loader.get_engine("html") is Html


def test_loader__unknown_engine__raises():
    with pytest.raises(ValueError, match="nope"):
        loader.get_engine("nope")


def test_loader__path_is_not_a_name():
    with pytest.raises(ValueError):
        loader.get_engine("django_powerwiki.markup.md.Markdown")


def test_loader__choices_are_names_and_labels():
    assert loader.engine_field_choices() == [
        ("markdown", "Markdown"),
        ("restructuredtext", "reStructuredText"),
        ("plain", "Plain text"),
        ("html", "HTML"),
    ]


def test_loader__custom_engine(settings, engines):
    settings.POWERWIKI_MARKUP_ENGINES = {"shout": SHOUT}
    settings.POWERWIKI_MARKUP_ENGINE_DEFAULT = "shout"
    loader.load_engines()
    assert loader.get_engine("shout") is Shout
    assert loader.engine_field_choices() == [("shout", "Shout")]


def test_loader__swap_implementation_keeping_the_name(settings, engines):
    """Data refers to the name, so the class behind it can be replaced"""
    settings.POWERWIKI_MARKUP_ENGINES = {"markdown": SHOUT}
    loader.load_engines()
    assert loader.get_engine("markdown") is Shout
