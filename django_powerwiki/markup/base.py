from __future__ import annotations

import typing

import nh3
from django.contrib.auth.models import AbstractUser

from .. import app_settings
from ..tags import RenderContext, protect_escape

if typing.TYPE_CHECKING:
    from ..models import ApiKey, Page, Wiki


class MarkupEngine:
    wiki: Wiki
    page: Page
    label: str = "Unknown"
    cache: bool = False
    api_key: ApiKey | None = None
    context: RenderContext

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

    def render(
        self,
        raw: str,
        user: AbstractUser,
        cache: bool = False,
        api_key: ApiKey | None = None,
        state: dict | None = None,
        obj: object | None = None,
    ) -> str:
        """
        Render to html for the user

        Arguments:
            cache (bool): if True, this is being rendered for the cache. Avoid leaking
                data a user may not have permission for, or shouldn't show in search.
            api_key (ApiKey): if set, check API key access
            state (dict): shared with the tag hooks and tags through the render context
            obj (object): page (or other object) being rendered
        """
        self.cache = cache
        self.api_key = api_key
        self.context = RenderContext(
            obj=self.page if obj is None else obj,
            user=user,
            api_key=api_key,
            state={} if state is None else state,
        )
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
            html,
            wiki=self.wiki,
            page=self.page,
            user=user,
            cache=self.cache,
            api_key=self.api_key,
            context=self.context,
        )
        return html
