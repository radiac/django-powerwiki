"""
MCP tools and help

The tools are thin wrappers around the API actions
"""

from typing import Annotated, Any, Optional

import msgspec
from django.core.exceptions import ImproperlyConfigured
from django_mcpz.server import ToolError

from .. import app_settings
from ..api import actions
from ..markup.loader import engine_field_choices, get_engine
from .core import server


class Help:
    """
    Collect and build the help message
    """

    def __init__(self):
        self.sections: dict[str, Any] = {}

    def add(self, key: str, content: Any):
        """
        Add a section

        Arguments:
            ``key`` (str): unique name for the help section
            ``content`` (str|fn): help, or fn returning the help
        """
        if key in self.sections:
            raise ImproperlyConfigured(f"A help section {key!r} is already registered.")
        self.sections[key] = content

    def get(self) -> dict:
        """
        The result of the help tool
        """
        result = {}
        for key, content in self.sections.items():
            if callable(content):
                content = content()
            if content is not None:
                result[key] = content
        return result


help = Help()


def can_write_anywhere(request):
    """
    Permission check to see if this API key can write anywhere
    """
    api_key = request.api_key
    if api_key.wiki_access is None:
        return api_key.can_write
    return any(api_key.wiki_access.values())


def run(request, action, params=None, **extra):
    """
    Call an API action with the request's key

    Expected errors are re-raised as ToolError
    """
    kwargs = {f: getattr(params, f) for f in params.__struct_fields__} if params else {}
    kwargs.update(extra)
    try:
        return action(request.api_key, **kwargs)
    except (PermissionError, ValueError, LookupError) as e:
        raise ToolError(str(e))


def Arg(type_, description):
    """
    An argument type with a description
    """
    return Annotated[type_, msgspec.Meta(description=description)]


# Shared by every tool which pages its results
OffsetArg = Arg(
    int,
    "Number of results to skip. Leave out for the first page. To get the next page,"
    " pass the next_offset from the previous result; when next_offset is null there are"
    " no more results.",
)
PAGING = (
    " Results are paged: the result has results and next_offset. If next_offset is not"
    " null there are more, so call again with offset set to it; null means that was the"
    " last page."
)
WikiSlugArg = Arg(str, "Slug of the wiki, as given by list_wikis")
PagePathArg = Arg(
    str,
    "Path of the page in the wiki, eg 'guides/setup', as given by list_pages or search",
)
MARKUP_ENGINES = ", ".join(
    f"'{name}' ({label})" for name, label in engine_field_choices()
)


class ListWikisParams(msgspec.Struct):
    offset: OffsetArg = 0


class ListPagesParams(msgspec.Struct):
    wiki_slug: WikiSlugArg
    offset: OffsetArg = 0


class SearchParams(msgspec.Struct):
    query: Arg(str, "Words to search for in page titles and content")
    wiki_slugs: Arg(
        Optional[list[str]],
        "Slugs of the wikis to search, each including any wikis nested inside it. Leave"
        " out to search every wiki you can read.",
    ) = None
    limit: Arg(
        int,
        f"Maximum number of results in this page of results, from 1 to"
        f" {actions.SEARCH_LIMIT_MAX}. Default {actions.SEARCH_LIMIT_DEFAULT}.",
    ) = actions.SEARCH_LIMIT_DEFAULT
    offset: OffsetArg = 0


class GetPageParams(msgspec.Struct):
    wiki_slug: WikiSlugArg
    page_path: PagePathArg
    content: Arg(
        Optional[bool],
        "Include content: the raw source of the page, in its markup language. This is"
        " what you need to edit it. Default is true, unless html is true, in which case"
        " it defaults to false; set it to true as well to get both.",
    ) = None
    html: Arg(
        bool,
        "Include html: the page rendered as HTML, with links and media as absolute"
        " URLs. Use this to read the page as a reader sees it. Default false. Setting"
        " this leaves content out unless you also set content to true.",
    ) = False
    outline: Arg(
        bool,
        "Include outline: a list of the page's headings in order, each with its"
        " level (1 for h1) and text. Use this to see how a long page is structured."
        " Default false.",
    ) = False


class CreatePageParams(msgspec.Struct):
    wiki_slug: WikiSlugArg
    path: Arg(
        str,
        "Path for the new page. Use lowercase letters, numbers, hyphens and"
        " underscores; a forward-slash makes it a sub-page, eg 'guides/setup'.",
    )
    title: Arg(str, "Title of the page")
    content: Arg(str, "The page content, written in the markup engine's language")
    markup_engine: Arg(
        str,
        "Name of the markup engine the content is written in, which must be one of:"
        f" {MARKUP_ENGINES}. Each wiki has a default, shown by list_wikis; use that"
        " unless you have a reason not to. Call help to see how to write in each"
        " engine.",
    )


class UpdatePageParams(msgspec.Struct):
    wiki_slug: WikiSlugArg
    path: PagePathArg
    title: Arg(Optional[str], "New title. Leave out to keep the current title.") = None
    content: Arg(
        Optional[str],
        "New content, replacing all of the current content. Leave out to keep the"
        " current content. An empty string DELETES the page.",
    ) = None
    markup_engine: Arg(
        Optional[str],
        "Name of the markup engine to change the page to, which must be one of:"
        f" {MARKUP_ENGINES}. Leave out or leave blank to keep the current engine. If"
        " you change it, send content written in the new language.",
    ) = None


@server.tool(
    name="help",
    description=(
        "Get the instructions for using the wikis: the markup engines and how to write"
        " in each, how to link pages and assets, page path rules, paging, the get_page"
        " options and how to edit safely. Call this before creating or editing pages."
    ),
    read_only=True,
)
def help_tool(request):
    return help.get()


@server.tool(
    description=(
        "List the wikis you can read, ordered by title. Each has a slug (use this to"
        " refer to the wiki in other tools; for a nested wiki it includes its parents,"
        " eg 'projects.alpha'), parent (the slug of the wiki it is nested inside, or"
        " null), title, description, archived flag and"
        " markup_engine, which is the engine the wiki's pages are normally written in."
        + PAGING
    ),
    read_only=True,
)
def list_wikis(request, params: ListWikisParams):
    return run(request, actions.action_list_wikis, params)


@server.tool(
    description=(
        "List the pages in a wiki, ordered by path, 1000 at a time. Each has a path"
        " (use this to refer to the page in other tools), title, depth and is_locked."
        " It lists pages without content; use get_page to read one." + PAGING
    ),
    read_only=True,
)
def list_pages(request, params: ListPagesParams):
    return run(request, actions.action_list_pages, params)


@server.tool(
    description=(
        "Search pages across one or more wikis, best matches first. Each result has"
        " wiki_slug, wiki_title, path, title and a snippet of the text which matched."
        " It does not return page content; use get_page to read one." + PAGING
    ),
    read_only=True,
)
def search(request, params: SearchParams):
    return run(request, actions.action_search, params)


@server.tool(
    description=(
        "Get a wiki page. Always returns wiki_slug, path, title, markup_engine,"
        " is_locked, and links (pages this page links to) and backlinks (pages which"
        " link to it). Choose what else you need with content (raw source, the default),"
        " html (rendered page) and outline (headings); see each argument. To skim many"
        " pages use search snippets or outline rather than fetching every page's"
        " content."
    ),
    read_only=True,
)
def get_page(request, params: GetPageParams):
    content = params.content
    if content is None:
        # Raw content unless they only asked for the rendered page
        content = not params.html
    return run(
        request,
        actions.action_get_page,
        params,
        content=content,
        base_url=request.build_absolute_uri("/"),
    )


@server.tool(
    description=(
        "Create a new wiki page. Fails if the path is already used. Returns the path"
        " and title of the new page. Call help first if you have not, to see how"
        " to write in the markup engine you choose."
    ),
    permission=can_write_anywhere,
    destructive=False,
)
def create_page(request, params: CreatePageParams):
    return run(request, actions.action_create_page, params)


@server.tool(
    description=(
        "Update an existing wiki page; send only the fields you want to change. Setting"
        " content to an empty string DELETES the page. Returns the path and title, or"
        " deleted if it was deleted. Fails if the page is locked. Call help first"
        " if you have not, to see how to write in the page's markup engine."
    ),
    permission=can_write_anywhere,
    destructive=True,
)
def update_page(request, params: UpdatePageParams):
    return run(request, actions.action_update_page, params)


# Help

HELP_PAGING = (
    "Tools which list or search return results and next_offset. If next_offset is not"
    " null there are more results: call the tool again with offset set to next_offset."
    " When next_offset is null you have reached the end."
)

HELP_LINKS = (
    "Link to a page with [[path]] or [[path|label]] for the same wiki, and"
    " [[wiki:wiki_slug:path]] (or [[wiki:wiki_slug:path|label]]) for another wiki."
    " Link to an asset with [[asset:name]], and show an asset as an image with"
    " [[image:name]]. List the child pages of a page with [[index:path]], or of the"
    " current page with [[index:]]. These work in every markup engine. Pages track their"
    " links, so get_page shows what a page links to and what links to it (backlinks)."
    " A link to a page which does not exist is allowed, and starts working when that"
    " page is created."
)

HELP_PATHS = (
    "A wiki slug starts with a letter or number, then has letters, numbers, hyphens or"
    " underscores. A page path is the page's address in the wiki: use lowercase letters,"
    " numbers, hyphens and underscores, and '/' to put a page under another, eg"
    " 'guides/setup' is a child of 'guides'. Each part of a path must start with a"
    " letter or number. Use list_wikis for wiki slugs, and list_pages or search for page"
    " paths."
)

HELP_NESTING = (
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

HELP_GET_PAGE = (
    "get_page always returns the page's details and links. Choose the body you want:"
    " content is the raw source in the page's markup engine, which you need to edit it;"
    " html is the rendered page, for reading what a visitor sees; outline is the"
    " headings in order, for finding your way round a long page. content is on by"
    " default, but off if you ask for html, so set both to get both."
)

HELP_EDITING = (
    "Each wiki has a default markup_engine, which list_wikis shows. create_page needs"
    " you to choose one: use the wiki's own unless you have a reason not to, as the"
    " wiki's pages are normally written in it. To edit a page, write in the markup_engine"
    " get_page shows for that page. update_page replaces the whole content, so send the"
    " complete new text and not just the part you changed, and omit fields you do not"
    " want to change. Setting content to an empty string DELETES the page; do not do it"
    " unless you mean to. A locked page cannot be edited. Search before creating a page,"
    " to avoid duplicating one which already exists."
)


def engines_help():
    return [
        {
            "name": name,
            "label": label,
            "description": get_engine(name).describe(),
        }
        for name, label in engine_field_choices()
    ]


def nesting_help():
    # Only advise on using nested wikis when they can be created
    return HELP_NESTING if app_settings.NESTED else None


help.add("engines", engines_help)
help.add("links", HELP_LINKS)
help.add("paths", HELP_PATHS)
help.add("paging", HELP_PAGING)
help.add("get_page", HELP_GET_PAGE)
help.add("editing", HELP_EDITING)
help.add("nesting", nesting_help)
