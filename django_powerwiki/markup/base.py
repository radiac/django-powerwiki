from __future__ import annotations

import typing

import nh3
from django.contrib.auth.models import AbstractUser

from .. import app_settings
from ..tags import protect_escape

if typing.TYPE_CHECKING:
    from ..models import Page, Wiki


class MarkupEngine:
    wiki: Wiki
    page: Page
    label: str = "Unknown"
    cache: bool = False

    # How to write in this engine, for anything which has to write without a human
    # to guide it, eg an LLM. Say what syntax and extensions it supports, and what is
    # not allowed
    description: str = ""

    @classmethod
    def describe(cls) -> str:
        return cls.description or cls.label

    def __init__(self, wiki: Wiki, page: Page):
        self.wiki = wiki
        self.page = page

    def render(self, raw: str, user: AbstractUser, cache: bool = False) -> str:
        """
        Render to html for the user

        Arguments:
            cache (bool): if True, this is being rendered for the cache. Avoid leaking
                data a user may not have permission for, or shouldn't show in search.
        """
        self.cache = cache
        raw = protect_escape(raw)
        raw = self.pre(raw, user)
        html = self.to_html(raw, user)
        html = self.sanitise(html, user)
        html = self.post(html, user)
        return html

    def pre(self, raw: str, user: AbstractUser) -> str:
        return raw

    def to_html(self, raw: str, user: AbstractUser) -> str:
        raise NotImplementedError()

    def sanitise(self, html: str, user: AbstractUser) -> str:
        """
        Remove anything not allowed by POWERWIKI_ALLOWED_HTML
        """
        return nh3.clean(html, **app_settings.ALLOWED_HTML)

    def post(self, html: str, user: AbstractUser) -> str:
        from ..html import process

        html = process(
            html, wiki=self.wiki, page=self.page, user=user, cache=self.cache
        )
        return html
