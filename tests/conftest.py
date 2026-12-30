import pytest
from model_bakery import baker

from django_powerwiki.models import Asset, Page, Wiki
from django_powerwiki.tags import registry


@pytest.fixture
def wiki(db):
    return baker.make(Wiki, slug_part="slug")


@pytest.fixture
def page(db, wiki):
    return baker.make(Page, wiki=wiki, path="parent/page")


@pytest.fixture
def asset(db, wiki):
    return baker.make(Asset, wiki=wiki, name="image", _create_files=True)


@pytest.fixture
def clean_registry():
    """Remove any tags registered by a test"""
    before = dict(registry._tags)
    yield
    registry._tags = before
