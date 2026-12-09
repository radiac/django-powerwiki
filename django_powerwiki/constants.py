"""
Powerwiki constants
"""

# Permissions
PERM_SU = 3
PERM_STAFF = 2
PERM_USERS = 1
PERM_PUBLIC = 0
PERM_CHOICES = (
    (PERM_SU, "Superusers only"),
    (PERM_STAFF, "Staff only"),
    (PERM_USERS, "All users"),
    (PERM_PUBLIC, "Public"),
)

MANAGE_PERM_CHOICES = (
    (PERM_SU, "Superusers only"),
    (PERM_STAFF, "Staff and superusers"),
)

# URL scheme names
SCHEME_WIKI = "wiki"
SCHEME_ASSET = "asset"
SCHEME_IMAGE = "image"
SCHEME_INDEX = "index"

# URL patterns
WIKI_SLUG_PATTERN = r"[a-zA-Z0-9][-\w]*(?:\.[a-zA-Z0-9][-\w]*)*"
PAGE_PATH_PATTERN = r"[a-zA-Z0-9].*?(/[a-zA-Z0-9][- \w]*)*"
ASSET_NAME_PATTERN = r"[a-zA-Z0-9].*?"

# Powerwiki tags
TAG_OPEN = "[["
TAG_SCHEME_SEPARATOR = ":"
TAG_LABEL_SEPARATOR = "|"
TAG_CLOSE = "]]"


# Markup engines, by the name stored in the database
MARKUP_ENGINES_DEFAULT = {
    "markdown": "django_powerwiki.markup.md.Markdown",
    "restructuredtext": "django_powerwiki.markup.rest.RestructuredText",
    "plain": "django_powerwiki.markup.plain.PlainText",
    "html": "django_powerwiki.markup.html.Html",
}
MARKUP_ENGINE_NAME_DEFAULT = "markdown"

# Allowed HTML, dict of arguments for nh3.clean.
#
# Basic safe elements and attributes, with our own wiki url schemes
ALLOWED_HTML_DEFAULT = {
    "tags": {
        "a",
        "abbr",
        "b",
        "blockquote",
        "br",
        "caption",
        "cite",
        "code",
        "col",
        "colgroup",
        "dd",
        "del",
        "details",
        "dfn",
        "div",
        "dl",
        "dt",
        "em",
        "figcaption",
        "figure",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "img",
        "ins",
        "kbd",
        "li",
        "mark",
        "ol",
        "p",
        "pre",
        "q",
        "s",
        "samp",
        "small",
        "span",
        "strong",
        "sub",
        "summary",
        "sup",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "tt",
        "u",
        "ul",
        "var",
    },
    "attributes": {
        "*": {"class", "id", "title", "lang"},
        "a": {"href"},
        "img": {"src", "alt", "width", "height"},
        "td": {"colspan", "rowspan", "align"},
        "th": {"colspan", "rowspan", "align"},
        "table": {"border"},
        "col": {"span", "width"},
        "colgroup": {"span"},
        "ol": {"start"},
    },
    "url_schemes": {
        "http",
        "https",
        "mailto",
        SCHEME_WIKI,
        SCHEME_ASSET,
        SCHEME_IMAGE,
        SCHEME_INDEX,
    },
}
