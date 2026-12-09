"""
MCP server definition

The tools are thin wrappers around the API actions
"""

from typing import Annotated, Optional

from django.http import Http404, HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

import msgspec
from django_mcpz.server import MCPServer, ToolError

from .. import __version__, app_settings
from ..api import actions
from ..markup.loader import engine_field_choices
from ..models import ApiKey
from .help import get_help


def auth(request):
    """
    Authenticate with a powerwiki API key
    """
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return HttpResponse("Unauthorized", status=401)
    try:
        api_key = ApiKey.objects.select_related("user").get(
            key_hash=ApiKey.hash_key(header[7:])
        )
    except ApiKey.DoesNotExist:
        return HttpResponse("Unauthorized", status=401)
    if not api_key.user.is_active:
        return HttpResponse("Unauthorized", status=401)

    ApiKey.objects.filter(pk=api_key.pk).update(last_used_at=timezone.now())
    request.api_key = api_key
    request.user = api_key.user
    return None


server = MCPServer(
    name="django-powerwiki",
    version=__version__,
    instructions=(
        "Read, search and edit wiki pages. Call help first: it explains the markup"
        " engines, how to link pages, and how to call the other tools. Tools which list"
        " or search return a page of results and a next_offset; call again with that"
        " offset to get more."
    ),
    auth=auth,
)


@csrf_exempt
def view(request):
    """
    The MCP endpoint
    """
    if not app_settings.MCP:
        raise Http404
    return server(request)


def can_write(request):
    """
    Permission check to see where the API key can write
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
OFFSET = (
    "Number of results to skip. Leave out for the first page. To get the next page,"
    " pass the next_offset from the previous result; when next_offset is null there are"
    " no more results."
)
PAGING = (
    " Results are paged: the result has results and next_offset. If next_offset is not"
    " null there are more, so call again with offset set to it; null means that was the"
    " last page."
)
WIKI_SLUG = "Slug of the wiki, as given by list_wikis"
PAGE_PATH = (
    "Path of the page in the wiki, eg 'guides/setup', as given by list_pages or search"
)
MARKUP_ENGINES = ", ".join(
    f"'{name}' ({label})" for name, label in engine_field_choices()
)
MARKUP_ENGINE_REQUIRED = (
    "Name of the markup engine the content is written in, which must be one of:"
    f" {MARKUP_ENGINES}. Each wiki has a default, shown by list_wikis; use that unless"
    " you have a reason not to. Call help to see how to write in each engine."
)


class ListWikisParams(msgspec.Struct):
    offset: Arg(int, OFFSET) = 0


class ListPagesParams(msgspec.Struct):
    wiki_slug: Arg(str, WIKI_SLUG)
    offset: Arg(int, OFFSET) = 0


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
    offset: Arg(int, OFFSET) = 0


class GetPageParams(msgspec.Struct):
    wiki_slug: Arg(str, WIKI_SLUG)
    page_path: Arg(str, PAGE_PATH)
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
    wiki_slug: Arg(str, WIKI_SLUG)
    path: Arg(
        str,
        "Path for the new page. Use lowercase letters, numbers, hyphens and"
        " underscores; a forward-slash makes it a sub-page, eg 'guides/setup'.",
    )
    title: Arg(str, "Title of the page")
    content: Arg(str, "The page content, written in the markup engine's language")
    markup_engine: Arg(
        str,
        MARKUP_ENGINE_REQUIRED,
    )


class UpdatePageParams(msgspec.Struct):
    wiki_slug: Arg(str, WIKI_SLUG)
    path: Arg(str, PAGE_PATH)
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
    return get_help()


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
    permission=can_write,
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
    permission=can_write,
    destructive=True,
)
def update_page(request, params: UpdatePageParams):
    return run(request, actions.action_update_page, params)
