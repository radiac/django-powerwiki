from django.contrib.auth.models import AbstractUser
from django.utils.html import linebreaks

from .base import MarkupEngine


class PlainText(MarkupEngine):
    label = "Plain text"
    description = (
        "Plain text. Blank lines make paragraphs and single line breaks are kept."
        " There is no formatting, and any HTML is escaped so it shows as text. Wiki"
        " links in [[double brackets]] still work."
    )
    extensions = ["extra"]

    def to_html(self, raw: str, user: AbstractUser) -> str:
        return linebreaks(raw, autoescape=True)
