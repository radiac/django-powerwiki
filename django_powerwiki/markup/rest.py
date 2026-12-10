from django.contrib.auth.models import AbstractUser
from django.utils.html import escape

from docutils import nodes, utils
from docutils.core import publish_parts
from docutils.parsers.rst.roles import _roles, set_implicit_options

from ..utils import slugify_path
from .base import MarkupEngine


def role_link_wiki(name, rawtext, text, lineno, inliner, options={}, content=[]):
    node = nodes.reference(
        rawtext, utils.unescape(text), refuri=slugify_path(text), **options
    )
    return [node], []


def role_link_asset(name, rawtext, text, lineno, inliner, options={}, content=[]):
    node = nodes.reference(
        rawtext, utils.unescape(text), refuri=f"asset:{slugify_path(text)}", **options
    )
    return [node], []


# According to docutils we're supposed to call roles.register_local_role, but that would
# potentially clash with any other use of docutils in the system. We'll therefore
# reimplement it in this module - calling `set_implicit_options` directly, then setting
# and unsetting _roles within the markup engine later using TmpRole
set_implicit_options(role_link_wiki)
set_implicit_options(role_link_asset)


class TmpRole:
    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def __enter__(self):
        self.archive = _roles.pop(self.name, None)
        _roles[self.name] = self.fn

    def __exit__(self, type, value, traceback):
        del _roles[self.name]
        if self.archive is not None:
            _roles[self.name] = self.archive


class RestructuredText(MarkupEngine):
    label = "reStructuredText"
    description = (
        "reStructuredText: headings are underlined (=, -, ~), with lists, simple and"
        " grid tables, literal blocks (::), code (.. code::) and admonitions (.. note::)."
        " Link to pages and assets with the roles :wiki:`Page Name` and"
        " :asset:`name`. The raw and include directives are disabled."
    )
    docutils_settings = {
        "doctitle_xform": False,
        # Authors can't embed raw html or read files from the server
        "raw_enabled": False,
        "file_insertion_enabled": False,
        # Or use the server's docutils config to turn that back on
        "_disable_config": True,
    }

    def to_html(self, raw: str, user: AbstractUser) -> str:
        # Prepare docutils for custom roles
        with TmpRole("wiki", role_link_wiki), TmpRole("asset", role_link_asset):
            # Convert to HTML
            try:
                parts = publish_parts(
                    source=raw,
                    writer_name="html",
                    settings_overrides=self.docutils_settings,
                )
            except Exception as e:
                return (
                    '<div class="powerwiki-render-error">'
                    f"RST render error: {escape(str(e))}"
                    "</div>"
                )
        return parts["fragment"]
