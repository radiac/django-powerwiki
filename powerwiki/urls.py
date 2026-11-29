from django.urls import include, path, re_path

from . import app_settings, views
from .constants import ASSET_NAME_PATTERN, PAGE_PATH_PATTERN, WIKI_SLUG_PATTERN


app_name = "powerwiki"


url_dict = {}
url_prefix = ""

if app_settings.SINGLE_MODE:
    url_dict = {
        "wiki_slug": app_settings.SINGLE_SLUG,
    }

else:
    url_prefix = rf"(?P<wiki_slug>{WIKI_SLUG_PATTERN})/"


urlpatterns = [
    path("_api-keys/", views.api_keys, name="api-keys"),
    path("_api/1/", include("powerwiki.api.urls")),
    path("_search/", views.search_all, name="search"),
    re_path(
        rf"^{url_prefix}(?P<page_path>{PAGE_PATH_PATTERN})/_edit/$",
        views.page_edit,
        url_dict,
        name="page-edit",
    ),
    re_path(
        rf"^{url_prefix}(?P<page_path>{PAGE_PATH_PATTERN})/$",
        views.page,
        url_dict,
        name="page",
    ),
    re_path(
        rf"^{url_prefix}_import/$",
        views.wiki_import,
        url_dict,
        name="import",
    ),
    re_path(
        rf"^{url_prefix}_pages/$",
        views.wiki_pages,
        url_dict,
        name="wiki-pages",
    ),
    re_path(
        rf"^{url_prefix}_assets/$",
        views.wiki_assets,
        url_dict,
        name="wiki-assets",
    ),
    re_path(
        rf"^{url_prefix}_settings/$",
        views.wiki_settings,
        url_dict,
        name="wiki-settings",
    ),
    re_path(
        rf"^{url_prefix}_search/$",
        views.search,
        url_dict,
        name="search",
    ),
    re_path(
        rf"^{url_prefix}_asset/(?P<asset_name>{ASSET_NAME_PATTERN})/_edit/$",
        views.asset_edit,
        url_dict,
        name="asset-edit",
    ),
    re_path(
        rf"^{url_prefix}_asset/(?P<asset_name>{ASSET_NAME_PATTERN})/$",
        views.asset,
        url_dict,
        name="asset",
    ),
    re_path(rf"^{url_prefix}$", views.page, url_dict, name="page"),
]

if not app_settings.SINGLE_MODE:
    urlpatterns += [
        re_path(r"^$", views.index, name="index"),
        path("_wiki/add/", views.wiki_create, name="wiki-add"),
    ]
