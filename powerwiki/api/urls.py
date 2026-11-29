from django.urls import path, re_path

from ..constants import PAGE_PATH_PATTERN, WIKI_SLUG_PATTERN
from .views import (
    PageDetailView,
    PageListView,
    SearchView,
    WikiListView,
)


page_url = rf"^wikis/(?P<wiki_slug>{WIKI_SLUG_PATTERN})/pages/"

urlpatterns = [
    path("wikis/", WikiListView.as_view(), name="api-wikis"),
    re_path(
        rf"{page_url}(?P<page_path>{PAGE_PATH_PATTERN})/$",
        PageDetailView.as_view(),
        name="api-page",
    ),
    re_path(rf"{page_url}$", PageListView.as_view(), name="api-page-list"),
    path("search/", SearchView.as_view(), name="api-search"),
]
