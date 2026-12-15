"""
API key permissions

A key never gives its user more access than they have, and can restrict them to
specific wikis.
"""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.api.actions import get_wiki
from django_powerwiki.models import ApiKey, Wiki, WikiApiPermission, WikiUserPermission


User = get_user_model()


@pytest.fixture
def user(db):
    return baker.make(User)


@pytest.fixture
def api_key(user):
    """Not restricted; read and write"""
    return baker.make(ApiKey, user=user, all_wikis=True, can_write=True)


@pytest.fixture
def readonly_key(user):
    return baker.make(ApiKey, user=user, all_wikis=True)


@pytest.fixture
def scoped_key(user):
    return baker.make(ApiKey, user=user)


@pytest.fixture
def public_wiki(db):
    """Readable by all; editable by superusers only"""
    return baker.make(
        Wiki, perm_read=constants.PERM_PUBLIC, perm_edit=constants.PERM_SU
    )


@pytest.fixture
def public_rw_wiki(db):
    """Readable and editable by all"""
    return baker.make(
        Wiki, perm_read=constants.PERM_PUBLIC, perm_edit=constants.PERM_PUBLIC
    )


@pytest.fixture
def su_wiki(db):
    """Superusers only"""
    return baker.make(Wiki, perm_read=constants.PERM_SU, perm_edit=constants.PERM_SU)


def test_api_key__generate__returns_key_and_its_hash():
    raw, key_hash = ApiKey.generate()
    assert raw.startswith("pwk_")
    assert key_hash == ApiKey.hash_key(raw)
    assert raw not in key_hash


def test_api_key__generate__unique():
    assert ApiKey.generate()[0] != ApiKey.generate()[0]


def test_api_key__wiki_access__unrestricted_is_none(api_key):
    assert api_key.wiki_access is None


def test_api_key__wiki_access__restricted_maps_wiki_to_write(
    scoped_key, public_wiki, public_rw_wiki
):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=public_wiki, can_write=False)
    baker.make(
        WikiApiPermission, api_key=scoped_key, wiki=public_rw_wiki, can_write=True
    )
    assert scoped_key.wiki_access == {public_wiki.pk: False, public_rw_wiki.pk: True}


def test_api_key__delete__removes_wiki_permissions(scoped_key, public_wiki):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=public_wiki)
    scoped_key.delete()
    assert WikiApiPermission.objects.count() == 0


def test_api_key__deleting_last_wiki_leaves_scope_empty(
    scoped_key, public_wiki, public_rw_wiki
):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=public_wiki, can_write=True)
    public_wiki.delete()

    key = ApiKey.objects.get(pk=scoped_key.pk)
    assert key.wiki_access == {}
    assert list(Wiki.objects.can_api_read(key)) == []
    assert not public_rw_wiki.can_api_read(key)
    assert not public_rw_wiki.can_api_write(key)


def test_wiki_api_permission__duplicate__rejected(scoped_key, public_wiki):
    baker.make(WikiApiPermission, api_key=scoped_key, wiki=public_wiki)
    with pytest.raises(IntegrityError):
        WikiApiPermission.objects.create(api_key=scoped_key, wiki=public_wiki)


# Wiki.can_api_read


def test_can_api_read__unrestricted__allowed(public_wiki, api_key):
    assert public_wiki.can_api_read(api_key) is True


def test_can_api_read__listed__allowed(public_wiki, scoped_key):
    baker.make(WikiApiPermission, wiki=public_wiki, api_key=scoped_key)
    assert public_wiki.can_api_read(scoped_key) is True


def test_can_api_read__restricted_to_other_wiki__blocked(
    public_wiki, public_rw_wiki, scoped_key
):
    baker.make(WikiApiPermission, wiki=public_rw_wiki, api_key=scoped_key)
    assert public_wiki.can_api_read(scoped_key) is False


def test_can_api_read__user_cannot_read__blocked(su_wiki, api_key):
    assert su_wiki.can_api_read(api_key) is False


def test_can_api_read__listed_but_user_cannot_read__blocked(su_wiki, scoped_key):
    """A key can't give its user access they don't have"""
    baker.make(WikiApiPermission, wiki=su_wiki, api_key=scoped_key, can_write=True)
    assert su_wiki.can_api_read(scoped_key) is False


# Wiki.can_api_write


def test_can_api_write__unrestricted__uses_key_flag(
    public_rw_wiki, api_key, readonly_key
):
    assert public_rw_wiki.can_api_write(api_key) is True
    assert public_rw_wiki.can_api_write(readonly_key) is False


def test_can_api_write__listed__uses_wiki_flag(public_rw_wiki, scoped_key):
    permission = baker.make(
        WikiApiPermission, wiki=public_rw_wiki, api_key=scoped_key, can_write=False
    )
    assert public_rw_wiki.can_api_write(scoped_key) is False
    permission.can_write = True
    permission.save()
    scoped_key = ApiKey.objects.get(pk=scoped_key.pk)
    assert public_rw_wiki.can_api_write(scoped_key) is True


def test_can_api_write__listed__overrides_key_flag(public_rw_wiki, scoped_key):
    """Restricted keys use the wiki's write flag, not the key's"""
    baker.make(
        WikiApiPermission, wiki=public_rw_wiki, api_key=scoped_key, can_write=True
    )
    assert public_rw_wiki.can_api_write(scoped_key) is True


def test_can_api_write__restricted_to_other_wiki__blocked(public_rw_wiki, scoped_key):
    other = baker.make(Wiki, perm_read=constants.PERM_PUBLIC)
    baker.make(WikiApiPermission, wiki=other, api_key=scoped_key, can_write=True)
    assert public_rw_wiki.can_api_write(scoped_key) is False


def test_can_api_write__user_cannot_edit__blocked(public_wiki, api_key):
    """The key can write, but its user can't edit this wiki"""
    assert public_wiki.can_api_write(api_key) is False


def test_can_api_write__listed_but_user_cannot_edit__blocked(public_wiki, scoped_key):
    baker.make(WikiApiPermission, wiki=public_wiki, api_key=scoped_key, can_write=True)
    assert public_wiki.can_api_write(scoped_key) is False


# WikiQuerySet.can_api_read


def test_can_api_read__unrestricted__everything_the_user_can_read(
    api_key, public_wiki, public_rw_wiki, su_wiki
):
    assert set(Wiki.objects.can_api_read(api_key)) == {public_wiki, public_rw_wiki}


def test_can_api_read__restricted__only_listed(scoped_key, public_wiki, public_rw_wiki):
    baker.make(WikiApiPermission, wiki=public_wiki, api_key=scoped_key)
    assert list(Wiki.objects.can_api_read(scoped_key)) == [public_wiki]


def test_can_api_read__listed_but_user_cannot_read__excluded(scoped_key, su_wiki):
    baker.make(WikiApiPermission, wiki=su_wiki, api_key=scoped_key)
    assert list(Wiki.objects.can_api_read(scoped_key)) == []


def test_can_api_read__one_query_for_the_key(
    scoped_key, public_wiki, django_assert_num_queries
):
    baker.make(WikiApiPermission, wiki=public_wiki, api_key=scoped_key)
    with django_assert_num_queries(2):
        # The key's wikis, then the wikis
        list(Wiki.objects.can_api_read(scoped_key))
    with django_assert_num_queries(1):
        # The key's wikis are cached
        list(Wiki.objects.can_api_read(scoped_key))


# get_wiki: user and key permissions stack


def test_get_wiki__user_cannot_read__not_found_whatever_the_key(su_wiki, api_key):
    with pytest.raises(LookupError):
        get_wiki(su_wiki.slug, api_key)


def test_get_wiki__no_such_wiki__not_found(api_key):
    with pytest.raises(LookupError):
        get_wiki("no-such-wiki", api_key)


def test_get_wiki__readable__found(public_wiki, api_key):
    assert get_wiki(public_wiki.slug, api_key) == public_wiki


def test_get_wiki__restricted_to_other_wiki__not_found(
    public_wiki, public_rw_wiki, scoped_key
):
    """Not a permission error, which would say the wiki exists"""
    baker.make(WikiApiPermission, wiki=public_rw_wiki, api_key=scoped_key)
    with pytest.raises(LookupError):
        get_wiki(public_wiki.slug, scoped_key)


def test_get_wiki__write__user_cannot_edit__forbidden(public_wiki, api_key):
    """The key can write, but the user can't edit this wiki"""
    with pytest.raises(PermissionError):
        get_wiki(public_wiki.slug, api_key, require_write=True)


def test_get_wiki__write__user_can_edit__found(public_rw_wiki, api_key):
    assert get_wiki(public_rw_wiki.slug, api_key, require_write=True) == public_rw_wiki


def test_get_wiki__write__readonly_key__forbidden(public_rw_wiki, readonly_key):
    with pytest.raises(PermissionError):
        get_wiki(public_rw_wiki.slug, readonly_key, require_write=True)


def test_get_wiki__write__wiki_not_writable_for_key__forbidden(
    public_rw_wiki, scoped_key
):
    baker.make(
        WikiApiPermission, wiki=public_rw_wiki, api_key=scoped_key, can_write=False
    )
    with pytest.raises(PermissionError):
        get_wiki(public_rw_wiki.slug, scoped_key, require_write=True)


def test_get_wiki__write__user_permission_but_key_blocks__forbidden(
    user, scoped_key, su_wiki
):
    baker.make(WikiUserPermission, wiki=su_wiki, user=user, can_edit=True)
    baker.make(WikiApiPermission, wiki=su_wiki, api_key=scoped_key, can_write=False)
    with pytest.raises(PermissionError):
        get_wiki(su_wiki.slug, scoped_key, require_write=True)


def test_get_wiki__write__user_permission_and_key_allows__found(
    user, scoped_key, su_wiki
):
    baker.make(WikiUserPermission, wiki=su_wiki, user=user, can_edit=True)
    baker.make(WikiApiPermission, wiki=su_wiki, api_key=scoped_key, can_write=True)
    assert get_wiki(su_wiki.slug, scoped_key, require_write=True) == su_wiki
