"""
How to use the wikis, for the ``help`` tool

This is about the mechanics of powerwiki - what to send and what you get back - and not
about what to use a wiki for, which is up to whatever is using it.
"""

from .. import app_settings
from ..markup.loader import engine_field_choices, get_engine


# Shared by every tool which pages its results
PAGING = (
    "Tools which list or search return results and next_offset. If next_offset is not"
    " null there are more results: call the tool again with offset set to next_offset."
    " When next_offset is null you have reached the end."
)

LINKS = (
    "Link to a page with [[path]] or [[path|label]] for the same wiki, and"
    " [[wiki:wiki_slug:path]] (or [[wiki:wiki_slug:path|label]]) for another wiki."
    " Link to an asset with [[asset:name]], and show an asset as an image with"
    " [[image:name]]. List the child pages of a page with [[index:path]], or of the"
    " current page with [[index:]]. These work in every markup engine. Pages track their"
    " links, so get_page shows what a page links to and what links to it (backlinks)."
    " A link to a page which does not exist is allowed, and starts working when that"
    " page is created."
)

PATHS = (
    "A wiki slug starts with a letter or number, then has letters, numbers, hyphens or"
    " underscores. A page path is the page's address in the wiki: use lowercase letters,"
    " numbers, hyphens and underscores, and '/' to put a page under another, eg"
    " 'guides/setup' is a child of 'guides'. Each part of a path must start with a"
    " letter or number. Use list_wikis for wiki slugs, and list_pages or search for page"
    " paths."
)

NESTING = (
    "A wiki can be nested inside another. A nested wiki's slug has its parents' slugs"
    " before its own, joined by dots, eg 'projects.alpha': always use the whole slug."
    " Nesting wikis does two jobs. Within a topic, it groups information into separate"
    " searchable containers: put related material in its own nested wiki, eg"
    " 'projects.alpha', and you can search just that wiki, or search 'projects' to cover"
    " it and everything nested inside it. Across topics, it arranges wikis into a"
    " hierarchy so they are easy to find and organise; list_wikis shows each wiki's"
    " parent. Prefer a nested wiki when content is a distinct body of material you"
    " would want to search on its own, and pages (with '/' paths) when it belongs with"
    " the rest of that wiki's content."
)

GET_PAGE = (
    "get_page always returns the page's details and links. Choose the body you want:"
    " content is the raw source in the page's markup engine, which you need to edit it;"
    " html is the rendered page, for reading what a visitor sees; outline is the"
    " headings in order, for finding your way round a long page. content is on by"
    " default, but off if you ask for html, so set both to get both."
)

EDITING = (
    "Each wiki has a default markup_engine, which list_wikis shows. create_page needs"
    " you to choose one: use the wiki's own unless you have a reason not to, as the"
    " wiki's pages are normally written in it. To edit a page, write in the markup_engine"
    " get_page shows for that page. update_page replaces the whole content, so send the"
    " complete new text and not just the part you changed, and omit fields you do not"
    " want to change. Setting content to an empty string DELETES the page; do not do it"
    " unless you mean to. A locked page cannot be edited. Search before creating a page,"
    " to avoid duplicating one which already exists."
)


def get_help() -> dict:
    result = {
        "engines": [
            {
                "name": name,
                "label": label,
                "description": get_engine(name).describe(),
            }
            for name, label in engine_field_choices()
        ],
        "links": LINKS,
        "paths": PATHS,
        "paging": PAGING,
        "get_page": GET_PAGE,
        "editing": EDITING,
    }
    # Only advise on using nested wikis when they can be created
    if app_settings.NESTED:
        result["nesting"] = NESTING
    return result
