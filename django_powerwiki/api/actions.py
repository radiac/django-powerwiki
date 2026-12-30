"""
API actions
"""

from django.core.exceptions import ValidationError

from bs4 import BeautifulSoup

from .. import app_settings
from ..models import SNIPPET_START, SNIPPET_STOP, Page, Wiki
from ..tags import TagError


def get_wiki(wiki_slug, api_key, require_write=False):
    """
    Find a wiki for a key, checking permissions for both the key and its user

    A wiki which the key can't read is not found, whether that is because of the key or
    its user - saying otherwise would tell someone with a key that it exists.
    """
    try:
        wiki = Wiki.objects.get(slug=wiki_slug)
    except Wiki.DoesNotExist:
        raise LookupError(f"Wiki '{wiki_slug}' not found")

    if not wiki.can_api_read(api_key):
        raise LookupError(f"Wiki '{wiki_slug}' not found")

    if require_write and not wiki.can_api_write(api_key):
        raise PermissionError(f"No write access to wiki '{wiki_slug}'")

    return wiki


def get_page(wiki, page_path):
    try:
        return Page.objects.get(wiki=wiki, path=page_path)
    except Page.DoesNotExist:
        raise LookupError(f"Page '{page_path}' not found in wiki '{wiki.slug}'")


LIST_LIMIT = 1000


def paginate(queryset, offset):
    """
    Get a page of LIST_LIMIT items from a queryset, which must be ordered

    Returns (items, next_offset), where next_offset is None if there are no more.
    """
    offset = max(0, offset)
    # Fetch one more than we need, to see if there is a next page
    items = list(queryset[offset : offset + LIST_LIMIT + 1])
    next_offset = offset + LIST_LIMIT if len(items) > LIST_LIMIT else None
    return items[:LIST_LIMIT], next_offset


def action_list_wikis(api_key, offset=0):
    """
    List the wikis the key can read, LIST_LIMIT at a time

    Returns the results and the offset of the next page of results, which is None if
    there are no more.
    """
    # Titles aren't unique, so order by slug too to keep paging stable
    wikis, next_offset = paginate(
        Wiki.objects.can_api_read(api_key)
        .select_related("parent")
        .order_by("title", "slug"),
        offset,
    )
    return {
        "results": [
            {
                "slug": w.slug,
                "parent": w.parent.slug if w.parent_id else None,
                "title": w.title,
                "description": w.description,
                "archived": w.archived,
                "markup_engine": w.markup_engine,
            }
            for w in wikis
        ],
        "next_offset": next_offset,
    }


def action_list_pages(api_key, wiki_slug, offset=0):
    """
    List the pages in a wiki, LIST_LIMIT at a time

    Returns the results and the offset of the next page of results, which is None if
    there are no more.
    """
    wiki = get_wiki(wiki_slug, api_key)
    pages, next_offset = paginate(
        Page.objects.filter(wiki=wiki).order_by("path"), offset
    )
    return {
        "results": [
            {
                "path": p.path,
                "title": p.title,
                "depth": p.depth,
                "is_locked": p.is_locked,
            }
            for p in pages
        ],
        "next_offset": next_offset,
    }


SEARCH_LIMIT_DEFAULT = 50
SEARCH_LIMIT_MAX = 200


def action_search(
    api_key, query, wiki_slugs=None, limit=SEARCH_LIMIT_DEFAULT, offset=0
):
    """
    Search the wikis the key can read

    Results are paged

    Returns the results, the limit used and the offset of the next page of results,
    which is None if there are no more.
    """
    limit = max(1, min(limit, SEARCH_LIMIT_MAX))
    offset = max(0, offset)

    accessible = Wiki.objects.can_api_read(api_key)
    if wiki_slugs:
        accessible = accessible.in_trees(wiki_slugs)

    # Fetch one more than we need, to see if there is a next page
    pages = list(
        Page.objects.filter(wiki__in=accessible)
        .select_related("wiki")
        .search(query)[offset : offset + limit + 1]
    )
    has_next = len(pages) > limit

    return {
        "results": [
            {
                "wiki_slug": p.wiki.slug,
                "wiki_title": p.wiki.title,
                "path": p.path,
                "title": p.title,
                "snippet": p.snippet.replace(SNIPPET_START, "").replace(
                    SNIPPET_STOP, ""
                ),
            }
            for p in pages[:limit]
        ],
        "limit": limit,
        "next_offset": offset + limit if has_next else None,
    }


def action_get_page(
    api_key,
    wiki_slug,
    page_path,
    content=False,
    html=False,
    outline=False,
    base_url="",
):
    """
    Get a page's details and links

    The content is only included on request: the raw source, the rendered html (with
    links made absolute using base_url, if given) and/or an outline of its headings.
    """
    wiki = get_wiki(wiki_slug, api_key)
    page = get_page(wiki, page_path)

    # Only list links to and from wikis which this key can read
    accessible = Wiki.objects.can_api_read(api_key)
    links = (
        page.links.filter(wiki__in=accessible)
        .select_related("wiki")
        .order_by("wiki__title", "path")
    )
    backlinks = (
        page.backlinks.filter(wiki__in=accessible)
        .select_related("wiki")
        .order_by("wiki__title", "path")
    )

    data = {
        "wiki_slug": wiki.slug,
        "path": page.path,
        "title": page.title,
        "markup_engine": page.markup_engine,
        "is_locked": page.is_locked,
        "links": [p.as_ref() for p in links],
        "backlinks": [p.as_ref() for p in backlinks],
    }
    if content:
        data["content"] = page.content
    if html:
        data["html"] = str(page.render_content(api_key.user, base_url, api_key=api_key))
    if outline:
        soup = BeautifulSoup(
            str(page.render_content(api_key.user, api_key=api_key)),
            features=app_settings.HTML_PARSER,
        )
        data["outline"] = [
            {"level": int(tag.name[1]), "text": tag.get_text(strip=True)}
            for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        ]
    return data


def save_page(page: Page):
    """
    Validate and save a page, reporting problems as ValueError

    A tag can refuse a page when it is saved; the save is rolled back.
    """
    try:
        page.full_clean()
        page.save()
    except ValidationError as e:
        raise ValueError(str(e))
    except TagError as e:
        raise ValueError(str(e))


def action_create_page(api_key, wiki_slug, path, title, content, markup_engine=None):
    wiki = get_wiki(wiki_slug, api_key, require_write=True)

    if Page.objects.filter(wiki=wiki, path=path).exists():
        raise ValueError(f"Page '{path}' already exists in wiki '{wiki_slug}'")

    page = Page(
        wiki=wiki,
        path=path,
        title=title,
        content=content,
        markup_engine=markup_engine or wiki.markup_engine,
    )
    save_page(page)

    return {"path": page.path, "title": page.title}


def action_update_page(
    api_key, wiki_slug, path, title=None, content=None, markup_engine=None
):
    wiki = get_wiki(wiki_slug, api_key, require_write=True)
    page = get_page(wiki, path)

    if page.is_locked:
        raise PermissionError(f"Page '{path}' is locked and cannot be edited via API")

    # Empty content deletes the page, matching the UI behaviour
    if content is not None and content.strip() == "":
        page.delete()
        return {"deleted": True, "path": path}

    if title is not None:
        page.title = title
    if content is not None:
        page.content = content
    # Blank keeps the current engine
    if markup_engine:
        page.markup_engine = markup_engine

    save_page(page)
    return {"path": page.path, "title": page.title}
