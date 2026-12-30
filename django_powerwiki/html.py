"""
HTML tools
"""

import re
from collections import defaultdict
from typing import Optional, Tuple
from urllib.parse import urljoin, urlparse

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.utils.html import escape, format_html_join
from django.urls import Resolver404, resolve, reverse

from bs4 import BeautifulSoup

from . import app_settings
from .constants import (
    ASSET_NAME_PATTERN,
    PAGE_PATH_PATTERN,
    SCHEME_ASSET,
    SCHEME_WIKI,
    WIKI_SLUG_PATTERN,
)
from .models import ApiKey, Asset, Page, Wiki
from .tags import (
    RenderContext,
    Tag,
    parse,
    render_tag,
    run_hook,
    unprotect_escape,
)
from .utils import slugify_path


re_valid_wiki_slug = re.compile(rf"^{WIKI_SLUG_PATTERN}$")
re_valid_page_path = re.compile(rf"^{PAGE_PATH_PATTERN}$")
re_valid_asset_name = re.compile(rf"^{ASSET_NAME_PATTERN}$")


def get_wiki_root():
    if app_settings.SINGLE_MODE:
        return reverse("powerwiki:page")
    return reverse("powerwiki:index")


def parse_url(url: str, wiki: Wiki, page: Page) -> Optional[Tuple[str, str, str]]:
    """
    Parse a wiki URL

    Returns:
        (scheme, wiki_slug, page_path) if it's a wiki url
        None if it's not a wiki url
    """
    # Get the scheme
    if ":" not in url:
        return None

    scheme, wiki_path = url.split(":", 1)
    if scheme == "":
        scheme = SCHEME_WIKI
    elif scheme not in [SCHEME_WIKI, SCHEME_ASSET]:
        return None

    # Resolve wiki
    wiki_slug = wiki.slug
    if ":" in wiki_path:
        # Wiki is specified
        if app_settings.SINGLE_MODE:
            raise ValidationError(f"Wiki link {url} specifies a wiki in single mode")

        wiki_slug, page_path = wiki_path.split(":", 1)
        page_path = page_path.lstrip("/")

        if ":" in page_path:
            raise ValidationError(f"Wiki link {url} has too many sections")

    else:
        wiki_slug = wiki.slug
        page_path = wiki_path

    # Check values are valid
    if not re_valid_wiki_slug.match(wiki_slug):
        if scheme == SCHEME_WIKI:
            raise ValidationError(f"Wiki link {url} has an invalid wiki slug")
        else:
            raise ValidationError(f"Asset link {url} has an invalid wiki slug")
    if scheme == SCHEME_WIKI and not re_valid_page_path.match(page_path):
        raise ValidationError(f"Wiki link {url} has an invalid page path")
    if scheme == SCHEME_ASSET and not re_valid_asset_name.match(page_path):
        raise ValidationError(f"Asset link {url} has an invalid asset name")

    # Ensure path is slugified
    page_path = slugify_path(page_path)

    return scheme, wiki_slug, page_path


def find_wiki_url(url: str, wiki: Wiki, page: Page) -> Optional[Tuple[str, str, str]]:
    """
    Normalises urls into a wiki link, or return None if not a wiki link

    Returns:
        (scheme: str, wiki_slug: str, page_path: str)  A wiki link
    """
    # Absolute urls stay the same
    # TODO: Is there a faster way to do this? This should also detect the current site.
    is_absolute = bool(urlparse(url).netloc)
    if is_absolute:
        return

    # See if we have a wiki or asset url
    try:
        parsed = parse_url(url, wiki, page)
    except ValidationError:
        # Silence errors
        return

    if parsed:
        return parsed

    # Convert relative wiki paths
    page_url = page.get_absolute_url()
    if not url.startswith("./"):
        # Strip trailing / so foo:bar is a sibling of the current page
        # If url starts ./ we want it to be a child
        page_url = page_url.rstrip("/")

    normalised = urljoin(page_url, url)
    wiki_root = get_wiki_root()
    if normalised.startswith(wiki_root):
        # Relative to the root
        relative = normalised[len(wiki_root) :]

        if app_settings.SINGLE_MODE:
            return SCHEME_WIKI, wiki.slug, slugify_path(relative)

        elif "/" in relative:
            # The wiki's slug has dots which slugify would strip
            wiki_slug, page_path = relative.split("/", 1)
            return SCHEME_WIKI, wiki_slug.lower(), slugify_path(page_path)
        else:
            return SCHEME_WIKI, wiki.slug, slugify_path(relative)

    return


def clean(html: str, wiki: Wiki, page: Page):
    """
    Clean new HTML from the user

    * Convert relative paths to wiki urls
    """
    soup = BeautifulSoup(html, features=app_settings.HTML_PARSER)

    for tag_name, attr in app_settings.LINK_TAGS:
        # Tags without the attribute have no link
        for tag in soup.find_all(tag_name, attrs={attr: True}):
            parse_url(tag[attr], wiki, page)


def build_index(wiki: Wiki, path: str, user: AbstractUser) -> str:
    """
    Build an HTML index for the specified page

    An empty path is the root of the wiki.

    Returns an empty string if there are no pages to list.
    """
    if path:
        child_depth = path.count("/") + 1
        pages = Page.objects.filter(
            wiki=wiki, path__istartswith=f"{path}/", depth=child_depth
        ).order_by("title")
    else:
        pages = Page.objects.filter(wiki=wiki, depth=0).order_by("title")
    li = [
        f"""
            <li>
                <a
                    href="{escape(page.get_absolute_url())}"
                    data-edit="{escape(page.get_edit_url())}"
                    data-resolved="true"
                >{escape(page.title)}</a>
            </li>
        """
        for page in pages
    ]
    if not li:
        return ""
    return f'<ul class="powerwiki__index">{"".join(li)}</ul>'


def process(
    html: str,
    wiki: Optional[Wiki],
    page: Optional[Page],
    user: AbstractUser,
    cache: bool = False,
    api_key: Optional[ApiKey] = None,
    context: Optional[RenderContext] = None,
):
    """
    Render wiki tags and convert wiki links into relative paths

    Calls the tag hooks in this order: ``hook_parsed`` with the tags split out of the
    html, ``hook_html`` with the rendered soup, then ``hook_rendered`` with the
    finished html.

    Arguments:
        page (Page): If None, the html is not for a page and links are not resolved
        api_key (ApiKey): If set, only resolve wikis it can read
        context (RenderContext): If set, used for the render instead of a new one
    """
    if context is None:
        context = RenderContext(obj=page, user=user, api_key=api_key)

    # Render the tags, giving each hook the list of strings and tags first
    parsed = run_hook("hook_parsed", parse(html, unescape_params=True), context, cache)
    rendered = []
    for part in parsed:
        if isinstance(part, Tag):
            part = render_tag(part, context, cache=cache)
        rendered.append(part)
    html = "".join(rendered)

    soup = BeautifulSoup(html, features=app_settings.HTML_PARSER)
    soup = run_hook("hook_html", soup, context, cache)

    if page is not None:
        _resolve_links(soup, wiki, page, user, api_key)

    # Beautify html
    for text in soup.find_all(text=re.compile(" -> ")):
        beautified = text.replace(" -> ", " \u2192 ")
        text.replace_with(beautified)

    html = run_hook("hook_rendered", unprotect_escape(str(soup)), context, cache)

    if context.errors and not cache:
        errors = format_html_join(
            "",
            '<div class="powerwiki__error">{}</div>',
            ((message,) for message in context.errors),
        )
        html = errors + html
    return html


def _resolve_links(
    soup: BeautifulSoup,
    wiki: Wiki,
    page: Page,
    user: AbstractUser,
    api_key: Optional[ApiKey] = None,
):
    """
    Resolve links to wiki pages and assets in the soup, in place
    """
    # Build lookup tables for tags
    #   found[wiki][path] = [tag, tag, tag ...]
    page_tags = defaultdict(lambda: defaultdict(list))
    asset_tags = defaultdict(lambda: defaultdict(list))

    for tag_name, attr in app_settings.LINK_TAGS:
        # Tags without the attribute have no link
        for tag in soup.find_all(tag_name, attrs={attr: True}):
            if tag.has_attr("data-resolved"):
                continue

            wiki_url = find_wiki_url(tag[attr], wiki, page)

            if wiki_url is None:
                continue

            # We need to look up the pages and assets
            # Defer so we can do the lookup in one go
            scheme, wiki_slug, page_slug = wiki_url
            if scheme == SCHEME_WIKI:
                # We don't need to know anything concrete about a link yet, fake it
                page_tags[wiki_slug][page_slug].append((tag, attr))

            elif scheme == SCHEME_ASSET:
                asset_tags[wiki_slug][page_slug].append((tag, attr))

            else:
                continue

            tag["class"] = f"{tag.get('class', '')} powerwiki__{scheme}".strip()

    # Look up wikis and check permissions
    wiki_slugs = list(page_tags.keys()) + list(asset_tags.keys())
    if api_key:
        readable = Wiki.objects.can_api_read(api_key)
    else:
        readable = Wiki.objects.can_read(user)
    wikis = readable.filter(slug__in=wiki_slugs)
    available_wikis = {wiki.slug: wiki for wiki in wikis}

    # Look up and replace pages
    for wiki_slug, paths in page_tags.items():
        if wiki_slug in available_wikis:
            # Lookup pages for this wiki
            pages = Page.objects.filter(wiki__slug=wiki_slug, path__in=paths.keys())
            target_wiki = available_wikis[wiki_slug]
        else:
            pages = []
            target_wiki = Wiki(slug=wiki_slug)

        path_to_page = {page.path: page for page in pages}

        # Loop over paths
        for path, tags in paths.items():
            page = path_to_page.get(path)
            if not page:
                page = Page(wiki=target_wiki, path=path)

            for tag, attr in tags:
                tag[attr] = page.get_absolute_url()
                tag["data-edit"] = page.get_edit_url()
                if not page.pk:
                    tag["data-missing"] = True

                if not tag.contents and tag.name in app_settings.LINK_TAG_CONTAINERS:
                    if page.pk:
                        tag.string = page.title
                    else:
                        tag.string = path

                    if wiki.slug != wiki_slug and target_wiki.title:
                        tag.string = f"{target_wiki.title} -> {tag.string}"

    # Look up and replace assets
    for wiki_slug, paths in asset_tags.items():
        # We don't care if the wiki exists or not, we just need the slug for Asset url
        fake_wiki = Wiki(slug=wiki_slug)

        # Ignore assets the user can't access
        if wiki_slug in available_wikis:
            assets = Asset.objects.filter(
                wiki=available_wikis[wiki_slug], name__in=paths.keys()
            ).select_related("wiki")
        else:
            assets = []
        name_to_asset = {asset.name: asset for asset in assets}

        # Loop over paths
        for path, tags in paths.items():
            if path in name_to_asset:
                asset = name_to_asset[path]
                media_url = asset.get_media_url()
            else:
                asset = Asset(wiki=fake_wiki, name=path)
                media_url = ""

            edit_url = asset.get_edit_url()
            for tag, attr in tags:
                tag[attr] = media_url
                tag["data-edit"] = edit_url
                if not asset.pk:
                    tag["data-missing"] = True


def find_resolved(soup, scheme, name_kwarg):
    """
    Find all resolved wiki links

    Returns a set of (wiki_slug, name)
    """
    found = set()
    for tag in soup.find_all(class_=f"powerwiki__{scheme}"):
        try:
            match = resolve(tag.get("data-edit", ""))
        except Resolver404:
            continue
        if name_kwarg in match.kwargs:
            wiki_slug = match.kwargs.get("wiki_slug", app_settings.SINGLE_SLUG)
            found.add((wiki_slug, match.kwargs[name_kwarg]))
    return found


def make_absolute(html: str, base_url: str) -> str:
    """
    Make the links and media in rendered html absolute, so it works outside the site
    """
    soup = BeautifulSoup(html, features=app_settings.HTML_PARSER)
    for attr in ("href", "src"):
        for tag in soup.find_all(attrs={attr: True}):
            if not tag[attr].startswith("#"):
                tag[attr] = urljoin(base_url, tag[attr])
    return str(soup)
