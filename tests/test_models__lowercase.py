"""
Wiki slugs, page paths and asset names are always lower case
"""

import pytest
from django.core.files.base import ContentFile
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Asset, Page, Wiki


@pytest.fixture
def wiki(db):
    return baker.make(Wiki, slug_part="slug", perm_read=constants.PERM_PUBLIC)


# Saving


def test_wiki_save__slug_lowercased(db):
    wiki = Wiki.objects.create(title="W", slug_part="MyWiki")
    assert wiki.slug == "mywiki"
    assert Wiki.objects.get().slug == "mywiki"


def test_page_save__path_lowercased(wiki):
    page = Page.objects.create(wiki=wiki, title="T", path="Guides/Setup", content="x")
    assert page.path == "guides/setup"
    assert Page.objects.get().path == "guides/setup"


def test_page_save__depth_and_url_use_lowercase_path(wiki):
    page = Page.objects.create(wiki=wiki, title="T", path="A/B", content="x")
    assert page.depth == 1
    assert page.get_absolute_url().endswith("/slug/a/b/")


def test_page_save__existing_page_changed_to_upper__lowercased(wiki):
    page = baker.make(Page, wiki=wiki, path="a")
    page.path = "B"
    page.save()
    page.refresh_from_db()
    assert page.path == "b"


def test_asset_save__name_lowercased(wiki):
    asset = Asset(wiki=wiki, name="Logo")
    asset.file.save("logo.png", ContentFile(b"x"), save=False)
    asset.save()
    assert Asset.objects.get().name == "logo"


# Lookups find the lower case value whatever case they are given


def test_wiki_lookup__any_case(wiki):
    assert Wiki.objects.get(slug="SLUG") == wiki
    assert Wiki.objects.filter(slug__in=["Slug"]).get() == wiki


def test_page_lookup__any_case(wiki):
    page = baker.make(Page, wiki=wiki, path="guides/setup")
    assert Page.objects.get(wiki=wiki, path="Guides/SETUP") == page


# Validation


def test_page_full_clean__uppercase_path__normalised_not_rejected(wiki):
    page = Page(wiki=wiki, title="T", path="Guides/Setup", content="x")
    page.full_clean()
    assert page.path == "guides/setup"


def test_page_full_clean__duplicate_in_other_case__rejected(wiki):
    """
    Otherwise it would be a database error on save
    """
    from django.core.exceptions import ValidationError

    baker.make(Page, wiki=wiki, path="a")
    with pytest.raises(ValidationError):
        Page(wiki=wiki, title="T", path="A", content="x").full_clean()


def test_page_full_clean__other_invalid_characters__still_rejected(wiki):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        Page(wiki=wiki, title="T", path="a b", content="x").full_clean()


def test_wiki_full_clean__duplicate_slug_in_other_case__rejected(wiki):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        Wiki(title="T", slug_part="SLUG").full_clean(exclude=["logo"])
