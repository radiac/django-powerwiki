from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Prefetch
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from . import app_settings, constants, forms, html, models, utils
from .decorators import (
    edit_required,
    get_wiki,
    manage_required,
    permission_required,
    read_required,
)
from .tags import TagError
from .utils import reverse_to_asset, reverse_to_page, title_from_path


def get_api_keys_url(user):
    """
    URL for the user to manage their API keys, if they can
    """
    # API keys are for both the API and the MCP server
    if (app_settings.API or app_settings.MCP) and user.is_authenticated:
        return reverse("powerwiki:api-keys")
    return None


def get_wiki_context(wiki, user):
    """
    Template context shared by views which extend ``base_wiki.html``
    """
    return {
        "api_keys_url": get_api_keys_url(user),
        "pages_url": reverse_to_page("powerwiki:wiki-pages", wiki.slug),
        "assets_url": reverse_to_page("powerwiki:wiki-assets", wiki.slug),
        "settings_url": (
            reverse_to_page("powerwiki:wiki-settings", wiki.slug)
            if wiki.can_manage(user)
            else None
        ),
    }


@permission_required(app_settings.PERM_INDEX)
def index(request):
    """
    Index redirects to /index/
    """
    # Get all wikis that the user is allowed to read
    available_wikis = models.Wiki.objects.can_read(request.user)

    return render(
        request,
        "powerwiki/index.html",
        {
            "title": "Available Wikis",
            "active_wikis": available_wikis.active().tree(),
            "archived_wikis": available_wikis.archived().tree(),
            "body_class": "powerwiki_index",
            "search_form": forms.SearchForm(available_wikis=available_wikis),
            "api_keys_url": get_api_keys_url(request.user),
            "create_wiki_url": (
                reverse("powerwiki:wiki-add")
                if utils.has_permission(request.user, constants.PERM_STAFF)
                else None
            ),
        },
    )


@get_wiki
@read_required
def page(request, wiki, wiki_slug, page_path=None):
    """
    Show a wiki page
    """
    # Enforce canonical paths
    if page_path and page_path != page_path.lower():
        return HttpResponseRedirect(
            reverse_to_page("powerwiki:page", wiki_slug, page_path.lower())
        )

    # Hide the page path
    if not page_path:
        page_path = app_settings.FRONT_PATH

    # Look up page
    child_index = None
    try:
        page = models.Page.objects.get(wiki=wiki, path=page_path)
        title = page.full_title()
    except models.Page.DoesNotExist:
        page = None
        title = "New page: %s" % title_from_path(page_path)

        # Missing pages list any pages beneath them
        index_path = "" if page_path == app_settings.FRONT_PATH else page_path
        child_index = html.build_index(wiki, index_path, request.user)

    if wiki.can_edit(request.user):
        edit_url = reverse_to_page("powerwiki:page-edit", wiki_slug, page_path)

    else:
        edit_url = None

    # Pages which link here, if they're in a wiki the user can read
    backlinks = []
    if page:
        backlinks = (
            page.backlinks.filter(wiki__in=models.Wiki.objects.can_read(request.user))
            .select_related("wiki")
            .order_by("wiki__title", "path")
        )

    # Prepare page content
    return render(
        request,
        "powerwiki/show.html",
        {
            "page": page,
            "backlinks": backlinks,
            "title": title,
            "wiki_slug": wiki_slug,
            "breadcrumbs": wiki.gen_breadcrumbs(page_path),
            "child_index": child_index,
            "edit_url": edit_url,
            **get_wiki_context(wiki, request.user),
            "body_class": "powerwiki_show",
        },
        status=404 if not page else None,
    )


@get_wiki
@read_required
def wiki_pages(request, wiki, wiki_slug):
    """
    Show a nested tree of all pages in the wiki
    """
    pages_url = reverse_to_page("powerwiki:wiki-pages", wiki_slug)

    return render(
        request,
        "powerwiki/wiki_pages.html",
        {
            "title": "All Pages",
            "wiki": wiki,
            "wiki_slug": wiki_slug,
            "breadcrumbs": (
                wiki.gen_breadcrumbs(app_settings.FRONT_PATH)
                + [{"title": "All Pages", "class": "", "url": pages_url}]
            ),
            "page_tree": wiki.page_tree(),
            "body_class": "powerwiki_pages",
            **get_wiki_context(wiki, request.user),
        },
    )


@get_wiki
@read_required
def wiki_assets(request, wiki, wiki_slug):
    """
    Show a paginated list of all assets in the wiki
    """
    assets_url = reverse_to_page("powerwiki:wiki-assets", wiki_slug)
    assets = wiki.assets.prefetch_related(
        Prefetch("pages", queryset=models.Page.objects.select_related("wiki"))
    )
    paginator = Paginator(assets.order_by("name"), 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    return render(
        request,
        "powerwiki/wiki_assets.html",
        {
            "title": "All Assets",
            "wiki": wiki,
            "wiki_slug": wiki_slug,
            "breadcrumbs": (
                wiki.gen_breadcrumbs(app_settings.FRONT_PATH)
                + [{"title": "All Assets", "class": "", "url": assets_url}]
            ),
            "page_obj": page_obj,
            "body_class": "powerwiki_assets",
            **get_wiki_context(wiki, request.user),
        },
    )


@get_wiki
@read_required
def search(request, wiki, wiki_slug):
    """
    Search a wiki
    """
    available_wikis = models.Wiki.objects.can_read(request.user)

    get_data = request.GET.copy()
    if ("active_wikis" not in get_data) and ("archived_wikis" not in get_data):
        # Search this wiki and the wikis nested inside it
        searched = [wiki, *available_wikis.filter(pk__in=wiki.descendants())]
        get_data.setlist("active_wikis", [w.pk for w in searched if not w.archived])
        get_data.setlist("archived_wikis", [w.pk for w in searched if w.archived])

    form = forms.SearchForm(get_data, available_wikis=available_wikis)

    extra_context = {
        "wiki_slug": wiki_slug,
        "breadcrumbs": (
            wiki.gen_breadcrumbs(app_settings.FRONT_PATH)
            + [{"title": "Search", "class": "", "url": ""}]
        ),
    }

    return _search_common(request, form, extra_context)


def search_all(request):
    """
    Search all wikis
    """
    available_wikis = models.Wiki.objects.can_read(request.user)

    get_data = request.GET.copy()
    if ("active_wikis" not in get_data) and ("archived_wikis" not in get_data):
        get_data.setlist(
            "active_wikis", available_wikis.active().values_list("pk", flat=True)
        )

    form = forms.SearchForm(
        get_data,
        available_wikis=available_wikis,
    )

    return _search_common(request, form, {})


def _search_common(request, form, extra_context):
    if form.is_valid():
        query = form.cleaned_data["q"]
        wikis = form.cleaned_data["active_wikis"] | form.cleaned_data["archived_wikis"]
        pages = (
            models.Page.objects.filter(wiki__in=wikis)
            .select_related("wiki")
            .search(query)
        )
    else:
        pages = []
        query = ""

    context = {
        "title": "Search",
        "search_form": form,
        "search_query": query,
        "pages": pages,
        "body_class": "powerwiki_search",
    }
    context.update(extra_context)
    return render(request, "powerwiki/search.html", context)


@get_wiki
@edit_required
def page_edit(request, wiki, wiki_slug, page_path):
    """
    Edit a wiki page
    """
    # Page paths must always be lower case
    if page_path != page_path.lower():
        return HttpResponseRedirect(
            reverse_to_page("powerwiki:page-edit", wiki_slug, page_path.lower())
        )

    # Look up page
    try:
        page = models.Page.objects.get(wiki=wiki, path=page_path)
    except models.Page.DoesNotExist:
        page = None

    # Save or display form
    if request.method == "POST":
        if page:
            form = forms.PageForm(request.POST, instance=page)
        else:
            form = forms.PageForm(request.POST)

        if form.is_valid():
            # Check wiki hasn't been modified in the form
            if form.cleaned_data["wiki"] != wiki:
                # Don't worry about being helpful - this is a deliberate
                # attempt to subvert the authentication system
                messages.error(request, "Trying to save to invalid wiki.")
            elif not form.cleaned_data["content"].strip():
                if page is not None:
                    page.delete()
                messages.success(request, "Page deleted.")
                return HttpResponseRedirect(
                    reverse_to_page("powerwiki:page", wiki_slug)
                )
            else:
                try:
                    form.save()
                except TagError as e:
                    # A tag hook rejected the page, and the save was rolled back
                    form.add_error(None, str(e))
                    messages.error(request, "Error processing form.")
                else:
                    messages.success(request, "Page saved.")
                    return HttpResponseRedirect(
                        reverse_to_page("powerwiki:page", wiki_slug, page_path)
                    )
        else:
            messages.error(request, "Error processing form.")

    else:
        if page:
            form = forms.PageForm(instance=page)
        else:
            form = forms.PageForm(
                initial={
                    "wiki": wiki,
                    "title": title_from_path(page_path),
                    "path": page_path,
                }
            )

    return render(
        request,
        "powerwiki/edit.html",
        {
            "form": form,
            "title": "Edit page: %s" % page_path,
            "breadcrumbs": wiki.gen_breadcrumbs(page_path) + [{"title": "Edit page"}],
            "show_url": reverse_to_page("powerwiki:page", wiki_slug, page_path),
            "body_class": "powerwiki_edit",
        },
    )


@get_wiki
@read_required
def asset(request, wiki, wiki_slug, asset_name):
    """
    Show asset details
    """
    # Asset slugs must always be lower case
    if asset_name != asset_name.lower():
        return HttpResponseRedirect(
            reverse_to_asset("powerwiki:asset", wiki_slug, asset_name.lower())
        )

    asset = get_object_or_404(wiki.assets, name=asset_name)

    return render(
        request,
        "powerwiki/asset_details.html",
        {
            "asset": asset,
            "pages": asset.pages.select_related("wiki"),
            "title": f"Asset: {asset_name}",
            "wiki": wiki,
            "wiki_slug": wiki_slug,
            "breadcrumbs": (
                wiki.gen_breadcrumbs(app_settings.FRONT_PATH)
                + [{"title": asset_name, "class": "", "url": asset.get_absolute_url()}]
            ),
            "edit_url": asset.get_edit_url() if wiki.can_edit(request.user) else None,
            **get_wiki_context(wiki, request.user),
            "body_class": "powerwiki_asset",
        },
    )


@get_wiki
@edit_required
def asset_edit(request, wiki, wiki_slug, asset_name):
    """
    Edit an asset
    """
    # Asset slugs must always be lower case
    if asset_name != asset_name.lower():
        return HttpResponseRedirect(
            reverse_to_asset("powerwiki:asset", wiki_slug, asset_name.lower())
        )

    # Look up asset
    initial = {}
    try:
        asset = models.Asset.objects.get(wiki=wiki, name=asset_name)
    except models.Asset.DoesNotExist:
        asset = None
        initial = {
            "wiki": wiki,
            "name": asset_name,
        }

    # Save or display form
    if request.method == "POST":
        form = forms.AssetForm(request.POST, request.FILES, instance=asset)

        if form.is_valid():
            # Check wiki hasn't been modified in the form
            if form.cleaned_data["wiki"] != wiki:
                # Don't worry about being helpful - this is a deliberate
                # attempt to subvert the authentication system
                messages.error(request, "Trying to save to invalid wiki.")
            else:
                asset = form.save()
                messages.success(request, "Asset saved.")
                return HttpResponseRedirect(
                    reverse_to_asset("powerwiki:asset", wiki_slug, asset_name)
                )
        else:
            messages.error(request, "Error processing form.")

    else:
        form = forms.AssetForm(initial=initial, instance=asset)

    breadcrumbs = wiki.gen_breadcrumbs()
    if asset:
        breadcrumbs += [{"title": "Asset", "url": asset.get_absolute_url()}]
    breadcrumbs += [{"title": "Edit asset"}]

    return render(
        request,
        "powerwiki/asset_edit.html",
        {
            "form": form,
            "title": "Edit asset %s" % asset_name,
            "breadcrumbs": breadcrumbs,
            "body_class": "powerwiki_asset_edit",
        },
    )


@permission_required(constants.PERM_STAFF)
def wiki_create(request):
    """
    Create a new wiki
    """
    if request.method == "POST":
        form = forms.WikiCreateForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            # Staff can create wikis which staff can manage; a superuser's wikis
            # are managed by superusers until they decide otherwise
            wiki = form.save(commit=False)
            wiki.perm_manage = constants.PERM_STAFF
            if request.user.is_superuser:
                wiki.perm_manage = constants.PERM_SU
            wiki.save()
            return redirect(wiki.get_absolute_url())
    else:
        form = forms.WikiCreateForm(user=request.user)

    return render(
        request,
        "powerwiki/wiki_create.html",
        {
            "title": "Add Wiki",
            "breadcrumbs": [
                {"title": "Add Wiki", "class": "", "url": reverse("powerwiki:wiki-add")}
            ],
            "form": form,
            "body_class": "powerwiki_add",
        },
    )


@get_wiki
@manage_required
def wiki_settings(request, wiki, wiki_slug):
    """
    Change a wiki's settings and per-user permissions
    """
    if request.method == "POST":
        form = forms.WikiForm(
            request.POST, request.FILES, instance=wiki, user=request.user
        )
        formset = forms.wiki_user_permission_formset_factory(
            wiki, request.user, request.POST
        )
        if form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            return redirect(wiki.get_absolute_url())
    else:
        form = forms.WikiForm(instance=wiki, user=request.user)
        formset = forms.wiki_user_permission_formset_factory(wiki, request.user)

    settings_url = reverse_to_page("powerwiki:wiki-settings", wiki_slug)
    return render(
        request,
        "powerwiki/wiki_settings.html",
        {
            "title": f"{wiki.title} - Settings",
            "wiki": wiki,
            "wiki_slug": wiki_slug,
            "breadcrumbs": (
                wiki.gen_breadcrumbs(app_settings.FRONT_PATH)
                + [{"title": "Wiki Settings", "class": "", "url": settings_url}]
            ),
            "form": form,
            "formset": formset,
            "body_class": "powerwiki_settings",
            **get_wiki_context(wiki, request.user),
        },
    )


@login_required
def api_keys(request):
    """
    Manage the user's own API keys
    """
    if not (app_settings.API or app_settings.MCP):
        raise Http404
    new_key = request.session.pop("powerwiki_new_key", None)
    form = forms.ApiKeyForm()
    formset = forms.wiki_api_permission_formset_factory(
        request.user, instance=models.ApiKey(user=request.user)
    )

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "delete":
            key_id = request.POST.get("key_id", "")
            if key_id.isdigit():
                request.user.powerwiki_api_keys.filter(pk=key_id).delete()
                messages.success(request, "API key deleted.")
            return redirect("powerwiki:api-keys")

        if action == "create":
            form = forms.ApiKeyForm(request.POST)
            formset = forms.wiki_api_permission_formset_factory(
                request.user,
                data=request.POST,
                instance=models.ApiKey(user=request.user),
            )
            if form.is_valid():
                specific = (
                    form.cleaned_data["access_mode"] == forms.ApiKeyForm.ACCESS_SPECIFIC
                )
                if not specific or formset.is_valid():
                    raw_key, key_hash = models.ApiKey.generate()
                    with transaction.atomic():
                        api_key = models.ApiKey.objects.create(
                            user=request.user,
                            name=form.cleaned_data["name"],
                            key_hash=key_hash,
                            all_wikis=not specific,
                            # Specific wikis set their own write access
                            can_write=form.cleaned_data["can_write"] and not specific,
                        )
                        if specific:
                            formset.instance = api_key
                            formset.save()
                    request.session["powerwiki_new_key"] = raw_key
                    messages.success(
                        request,
                        "API key created. Copy it now - it will not be shown again.",
                    )
                    return redirect("powerwiki:api-keys")

    return render(
        request,
        "powerwiki/api_keys.html",
        {
            "title": "API Keys",
            "api_keys": request.user.powerwiki_api_keys.prefetch_related(
                Prefetch(
                    "wiki_permissions",
                    queryset=models.WikiApiPermission.objects.select_related("wiki"),
                )
            ),
            "form": form,
            "create_formset": formset,
            "new_key": new_key,
            "body_class": "powerwiki_api_keys",
            "api_root": (
                request.build_absolute_uri(
                    reverse("powerwiki:api-wikis").removesuffix("wikis/")
                )
                if app_settings.API
                else None
            ),
            "mcp_root": (
                request.build_absolute_uri(reverse("powerwiki:mcp"))
                if app_settings.MCP
                else None
            ),
        },
    )
