from django.contrib.auth.models import AbstractUser

from .. import app_settings
from .base import MarkupEngine


class Html(MarkupEngine):
    """
    Straight passthrough of HTML, sanitised by POWERWIKI_ALLOWED_HTML as normal
    """

    label = "HTML"

    @classmethod
    def describe(cls) -> str:
        """
        Describe what survives cleaning, which depends on POWERWIKI_ALLOWED_HTML
        """
        allowed = app_settings.ALLOWED_HTML
        tags = ", ".join(sorted(allowed["tags"])) if "tags" in allowed else None
        attributes = allowed.get("attributes", {})
        everywhere = ", ".join(sorted(attributes.get("*", ())))
        per_tag = ", ".join(
            f"{tag}[{', '.join(sorted(names))}]"
            for tag, names in sorted(attributes.items())
            if tag != "*" and names
        )
        schemes = ", ".join(sorted(allowed.get("url_schemes", ())))

        text = [
            "HTML, written directly. It is cleaned before it is shown: anything not"
            " allowed is silently removed, so scripts, styles, forms, embeds, event"
            " handlers and style attributes will not work."
        ]
        text.append(
            f"Allowed tags: {tags}."
            if tags
            else "Allowed tags: the cleaner's defaults."
        )
        if everywhere:
            text.append(f"Attributes allowed on every tag: {everywhere}.")
        if per_tag:
            text.append(f"Attributes allowed on specific tags: {per_tag}.")
        if schemes:
            text.append(f"Link schemes allowed: {schemes}.")
        return " ".join(text)

    def to_html(self, raw: str, user: AbstractUser) -> str:
        return raw
