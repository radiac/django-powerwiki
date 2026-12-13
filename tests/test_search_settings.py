"""
Postgres search is only used on a Postgres database
"""

import os

import pytest

from django_powerwiki.models import Page, Wiki


pytestmark = pytest.mark.skipif(
    bool(os.environ.get("POWERWIKI_TEST_POSTGRES")),
    reason="Assumes the tests are not running on Postgres",
)


def test_contrib_postgres_installed__not_postgres__plain_search(settings, db):
    settings.INSTALLED_APPS = [*settings.INSTALLED_APPS, "django.contrib.postgres"]
    wiki = Wiki.objects.create(title="W", slug_part="w")
    page = Page.objects.create(wiki=wiki, path="p", title="Giraffes", content="Tall")
    assert list(Page.objects.search("giraffes", snippets=False)) == [page]
