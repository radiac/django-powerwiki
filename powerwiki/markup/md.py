from django.contrib.auth.models import AbstractUser

import markdown

from .base import MarkupEngine


class Markdown(MarkupEngine):
    label = "Markdown"
    description = (
        "Markdown, with these extensions: tables (pipe tables, with alignment),"
        " fenced code blocks (```), footnotes ([^1]), definition lists, abbreviations,"
        " attribute lists ({: .class #id } after an element), and Markdown inside HTML"
        ' blocks (<div markdown="1">). Raw HTML is cleaned: scripts, styles and'
        " event handlers are removed."
    )
    extensions = [
        "abbr",
        "attr_list",
        "def_list",
        "fenced_code",
        "footnotes",
        "md_in_html",
        "tables",
    ]
    extension_configs = {
        "tables": {
            "use_align_attribute": True,
        }
    }

    def to_html(self, raw: str, user: AbstractUser) -> str:
        md = markdown.markdown(
            raw, extensions=self.extensions, extension_configs=self.extension_configs
        )
        return md
