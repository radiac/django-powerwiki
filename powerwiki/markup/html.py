from django.contrib.auth.models import AbstractUser

from .base import MarkupEngine


class Html(MarkupEngine):
    """
    Straight passthrough of HTML, sanitised by POWERWIKI_ALLOWED_HTML as normal
    """

    label = "HTML"

    def to_html(self, raw: str, user: AbstractUser) -> str:
        return raw
