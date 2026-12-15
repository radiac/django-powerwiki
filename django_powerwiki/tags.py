"""
Wiki tag definitions
"""

from __future__ import annotations

import typing
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import mark_safe

from .constants import (
    SCHEME_ASSET,
    SCHEME_IMAGE,
    SCHEME_INDEX,
    SCHEME_WIKI,
    TAG_CLOSE,
    TAG_LABEL_SEPARATOR,
    TAG_OPEN,
    TAG_SCHEME_SEPARATOR,
)

if typing.TYPE_CHECKING:
    from .models import ApiKey, Page, Wiki


# Shown in place of a tag which fails without saying why
ERROR_MESSAGE = "This tag could not be shown"

# Used for tags without a name, ie ``[[path]]``
DEFAULT_TAG = SCHEME_WIKI

# Special character to get escaped ``[\[`` past markup engines
ESCAPED_OPEN = ""


def protect_escape(raw: str) -> str:
    """
    Hide escaped tag openers from the markup engine
    """
    return raw.replace("[\\[", f"[{ESCAPED_OPEN}")


def unprotect_escape(html: str) -> str:
    """
    Turn hidden tag openers back into literal brackets
    """
    return html.replace(ESCAPED_OPEN, "[")


class TagError(Exception):
    """
    Raise in ``Tag.render`` if the tag is invalid
    """


@dataclass
class RenderContext:
    """
    Context for Tag.render
    """

    page: Page
    user: AbstractUser
    api_key: ApiKey | None = None

    @property
    def wiki(self) -> Wiki:
        return self.page.wiki


class Registry:
    """
    The tags which can be used in pages
    """

    def __init__(self):
        self._tags: dict[str, type[Tag]] = {}

    def register(self, tag_class: type[Tag]):
        name = tag_class.name
        existing = self._tags.get(name)
        if existing is not None and (
            (existing.__module__, existing.__qualname__)
            != (tag_class.__module__, tag_class.__qualname__)
        ):
            raise ValueError(
                f"Wiki tag '{name}' is already registered by"
                f" {existing.__module__}.{existing.__qualname__}"
            )
        self._tags[name] = tag_class

    def unregister(self, name: str):
        self._tags.pop(name, None)

    def get(self, name: str) -> type[Tag] | None:
        return self._tags.get(name)

    def __contains__(self, name: str) -> bool:
        return name in self._tags

    def __iter__(self):
        return iter(self._tags.values())


registry = Registry()


class Tag:
    """
    Base class wiki tags
    """

    abstract: typing.ClassVar[bool] = True

    #: Tag name used in ``[[name:...]]``
    name: typing.ClassVar[str]

    #: Human-readable name, and the static path of an svg icon, eg
    #: ``powerwiki/images/icons/link.svg`` - for ``{% static tag.icon %}``
    label: typing.ClassVar[str] = ""
    icon: typing.ClassVar[str] = ""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.__dict__.get("abstract", False):
            return
        # Don't inherit abstract=True from the base
        cls.abstract = False
        if not cls.__dict__.get("name") and not getattr(cls, "name", None):
            raise TypeError(f"{cls.__name__} needs a name, or abstract = True")
        if not cls.__dict__.get("label"):
            cls.label = cls.name.capitalize()
        registry.register(cls)

    def __init__(self, param: str):
        """
        Store the text after the name
        """
        self.param = param

    def render(self, context: RenderContext, cache: bool = False) -> str:
        """
        Return the complete HTML to replace the tag with

        Raise ``TagError`` with a message to show an error to the user.

        This is called after the page has been sanitised, so escape anything which
        came from the page.

        If ``cache`` is true, the output is being used to build the page's cached data.
        """
        raise NotImplementedError()


def split_label(param: str) -> tuple[str, str]:
    """
    Split ``path|label`` into ``(path, label)``
    """
    if TAG_LABEL_SEPARATOR in param:
        path, label = param.split(TAG_LABEL_SEPARATOR, 1)
        return path, label
    return param, ""


def parse(text: str) -> list[str | Tag]:
    """
    Split text into plain strings and tag instances

    The strings keep all of their whitespace. Anything which looks like a tag but isn't
    registered stays as a string.
    """
    parts: list[str | Tag] = []
    ptr = 0
    while True:
        match_open = text.find(TAG_OPEN, ptr)
        if match_open == -1:
            break
        match_close = text.find(TAG_CLOSE, match_open)
        if match_close == -1:
            break
        end = match_close + len(TAG_CLOSE)
        inner = text[match_open + len(TAG_OPEN) : match_close]

        if TAG_SCHEME_SEPARATOR in inner:
            name, param = inner.split(TAG_SCHEME_SEPARATOR, 1)
            name = name or DEFAULT_TAG
            if name not in registry:
                # Not one of ours - leave the text as it is, and carry on after the
                # opening brackets in case there's a real tag inside
                parts.append(text[ptr : match_open + len(TAG_OPEN)])
                ptr = match_open + len(TAG_OPEN)
                continue
        else:
            name, param = DEFAULT_TAG, inner

        if ptr != match_open:
            parts.append(text[ptr:match_open])
        parts.append(registry.get(name)(param))
        ptr = end

    if ptr < len(text):
        parts.append(text[ptr:])

    # Join neighbouring strings
    merged: list[str | Tag] = []
    for part in parts:
        if isinstance(part, str) and merged and isinstance(merged[-1], str):
            merged[-1] += part
        else:
            merged.append(part)
    return merged


def render_tag(tag: Tag, context: RenderContext, cache: bool = False) -> str:
    """
    Render a tag, or an error message in its place if it can't be rendered

    When ``DEBUG`` is on, exceptions other than ``TagError`` are raised.
    """
    try:
        # Like a template variable: html must be marked safe, anything else is escaped
        return conditional_escape(tag.render(context, cache=cache))
    except TagError as e:
        message = str(e) or ERROR_MESSAGE
    except Exception:
        if settings.DEBUG:
            raise
        message = ERROR_MESSAGE
    if cache:
        return ""
    return format_html('<div class="powerwiki__error">{}</div>', message)


class LinkTag(Tag):
    """
    A link to something in a wiki, eg ``[[wiki:path|label]]``
    """

    abstract = True

    def get_target(self) -> tuple[str, str]:
        path, label = split_label(self.param)
        if not path:
            raise TagError("No path")
        return path, label

    def render(self, context: RenderContext, cache: bool = False) -> str:
        path, label = self.get_target()
        return format_html('<a href="{}:{}">{}</a>', self.name, path, label)


class WikiTag(LinkTag):
    """
    Link to a page: ``[[path]]``, ``[[path|label]]``, ``[[wiki:slug:path]]``
    """

    name = SCHEME_WIKI
    icon = "powerwiki/images/icons/link.svg"


class AssetTag(LinkTag):
    """
    Link to an asset: ``[[asset:name|label]]``
    """

    name = SCHEME_ASSET
    icon = "powerwiki/images/icons/asset.svg"


class ImageTag(LinkTag):
    """
    Show an asset as an image: ``[[image:name]]``
    """

    name = SCHEME_IMAGE
    icon = "powerwiki/images/icons/image.svg"

    def render(self, context: RenderContext, cache: bool = False) -> str:
        path, label = self.get_target()
        if label:
            raise TagError("An image can't have a label")
        return format_html('<img src="{}:{}">', SCHEME_ASSET, path)


class IndexTag(Tag):
    """
    List the child pages of a page: ``[[index:]]`` or ``[[index:path]]``
    """

    name = SCHEME_INDEX
    icon = "powerwiki/images/icons/index.svg"

    def render(self, context: RenderContext, cache: bool = False) -> str:
        from .html import build_index

        if TAG_LABEL_SEPARATOR in self.param:
            raise TagError("An index can't have a label")

        # Irrelevant to search or links
        if cache:
            return ""

        # build_index escapes everything it takes from pages
        return mark_safe(
            build_index(
                wiki=context.wiki,
                path=self.param or context.page.path,
                user=context.user,
            )
        )
