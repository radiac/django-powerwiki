"""
Permissions are inherited down the wiki tree

Access granted on a wiki always reaches the wikis nested inside it. Nothing can block
it, and nothing is stored per descendant.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import ApiKey, Wiki, WikiApiPermission, WikiUserPermission


User = get_user_model()


@pytest.fixture
def user(db):
    return baker.make(User)


@pytest.fixture
def tree(db):
    """a > a.b > a.b.c, a > a.d, and a separate root x - all superuser only"""
    a = Wiki.objects.create(title="A", slug_part="a")
    b = Wiki.objects.create(title="B", slug_part="b", parent=a)
    c = Wiki.objects.create(title="C", slug_part="c", parent=b)
    d = Wiki.objects.create(title="D", slug_part="d", parent=a)
    x = Wiki.objects.create(title="X", slug_part="x")
    return a, b, c, d, x


def readable(user):
    return {w.slug for w in Wiki.objects.can_read(user)}


def managed(user):
    return {w.slug for w in Wiki.objects.can_manage(user)}


# Levels


def test_level__parent_public__descendants_readable(tree):
    a, b, c, d, x = tree
    a.perm_read = constants.PERM_PUBLIC
    a.save()
    anon = AnonymousUser()
    assert readable(anon) == {"a", "a.b", "a.b.c", "a.d"}
    assert c.can_read(anon)
    assert not x.can_read(anon)


def test_level__parent_users__anonymous_blocked(tree):
    a, b, c, d, x = tree
    a.perm_read = constants.PERM_USERS
    a.save()
    assert readable(AnonymousUser()) == set()
    assert not c.can_read(AnonymousUser())


def test_level__child_more_open_than_parent(tree):
    a, b, c, d, x = tree
    b.perm_read = constants.PERM_PUBLIC
    b.save()
    anon = AnonymousUser()
    assert readable(anon) == {"a.b", "a.b.c"}
    assert b.can_read(anon)
    assert c.can_read(anon)
    assert not a.can_read(anon)
    assert not d.can_read(anon)


def test_level__child_stricter_than_parent__cannot_block(tree):
    a, b, c, d, x = tree
    a.perm_read = constants.PERM_PUBLIC
    a.save()
    for wiki in (b, c):
        wiki.perm_read = constants.PERM_SU
        wiki.save()
    assert c.can_read(AnonymousUser())
    assert "a.b.c" in readable(AnonymousUser())


def test_level__edit(tree, user):
    a, b, c, d, x = tree
    a.perm_edit = constants.PERM_USERS
    a.save()
    assert c.can_edit(user)
    assert not x.can_edit(user)


def test_level__manage(tree):
    a, b, c, d, x = tree
    staff = baker.make(User, is_staff=True)
    a.perm_manage = constants.PERM_STAFF
    a.save()
    assert c.can_manage(staff)
    assert not x.can_manage(staff)
    assert managed(staff) == {"a", "a.b", "a.b.c", "a.d"}


def test_level__superuser_everything(tree):
    superuser = baker.make(User, is_superuser=True)
    assert readable(superuser) == {"a", "a.b", "a.b.c", "a.d", "x"}


# Per-user rows


def test_user__row_on_parent_reaches_descendants(tree, user):
    a, b, c, d, x = tree
    baker.make(WikiUserPermission, user=user, wiki=a, can_edit=False)
    assert readable(user) == {"a", "a.b", "a.b.c", "a.d"}
    assert c.can_read(user)
    assert not c.can_edit(user)
    assert not x.can_read(user)


def test_user__row_on_middle_reaches_below_only(tree, user):
    a, b, c, d, x = tree
    baker.make(WikiUserPermission, user=user, wiki=b)
    assert readable(user) == {"a.b", "a.b.c"}
    assert not a.can_read(user)
    assert not d.can_read(user)


def test_user__edit_and_manage_flags_inherited(tree, user):
    a, b, c, d, x = tree
    baker.make(WikiUserPermission, user=user, wiki=a, can_edit=True, can_manage=True)
    assert c.can_edit(user)
    assert c.can_manage(user)
    assert managed(user) == {"a", "a.b", "a.b.c", "a.d"}


def test_user__flags_resolve_independently(tree, user):
    a, b, c, d, x = tree
    baker.make(WikiUserPermission, user=user, wiki=a, can_edit=True)
    baker.make(WikiUserPermission, user=user, wiki=b, can_manage=True)
    assert c.can_edit(user)
    assert c.can_manage(user)
    assert not d.can_manage(user)
    assert managed(user) == {"a.b", "a.b.c"}


def test_user__child_created_later_is_covered(tree, user):
    a, b, c, d, x = tree
    baker.make(WikiUserPermission, user=user, wiki=a)
    new = Wiki.objects.create(title="N", slug_part="n", parent=c)
    assert new.can_read(user)
    assert "a.b.c.n" in readable(user)


def test_user__other_users_unaffected(tree, user):
    a, b, c, d, x = tree
    other = baker.make(User)
    baker.make(WikiUserPermission, user=user, wiki=a)
    assert readable(other) == set()


# API keys


def test_key__allowed_on_parent_reads_descendants(tree, user):
    a, b, c, d, x = tree
    user.is_superuser = True
    user.save()
    key = baker.make(ApiKey, user=user)
    baker.make(WikiApiPermission, api_key=key, wiki=a)
    assert c.can_api_read(key)
    assert not x.can_api_read(key)
    assert {w.slug for w in Wiki.objects.can_api_read(key)} == {
        "a",
        "a.b",
        "a.b.c",
        "a.d",
    }


def test_key__write_on_parent_reaches_descendants(tree, user):
    a, b, c, d, x = tree
    user.is_superuser = True
    user.save()
    key = baker.make(ApiKey, user=user)
    baker.make(WikiApiPermission, api_key=key, wiki=a, can_write=True)
    assert c.can_api_write(key)
    assert not x.can_api_write(key)


def test_key__write_on_middle_only(tree, user):
    a, b, c, d, x = tree
    user.is_superuser = True
    user.save()
    key = baker.make(ApiKey, user=user)
    baker.make(WikiApiPermission, api_key=key, wiki=a, can_write=False)
    baker.make(WikiApiPermission, api_key=key, wiki=b, can_write=True)
    assert c.can_api_write(key)
    assert b.can_api_write(key)
    assert not a.can_api_write(key)
    assert not d.can_api_write(key)
    assert d.can_api_read(key)


def test_key__rules_but_no_match_blocked(tree, user):
    a, b, c, d, x = tree
    user.is_superuser = True
    user.save()
    key = baker.make(ApiKey, user=user)
    baker.make(WikiApiPermission, api_key=key, wiki=x)
    assert not c.can_api_read(key)
    assert list(Wiki.objects.can_api_read(key)) == [x]


def test_key__all_wikis_unrestricted(tree, user):
    a, b, c, d, x = tree
    user.is_superuser = True
    user.save()
    key = baker.make(ApiKey, user=user, all_wikis=True, can_write=True)
    assert c.can_api_read(key)
    assert c.can_api_write(key)


def test_key__still_limited_by_owner(tree, user):
    a, b, c, d, x = tree
    key = baker.make(ApiKey, user=user)
    baker.make(WikiApiPermission, api_key=key, wiki=a, can_write=True)
    assert not c.can_api_read(key)
    assert not c.can_api_write(key)
    assert list(Wiki.objects.can_api_read(key)) == []


# Cost


def test_queryset__constant_queries(tree, user, django_assert_num_queries):
    a, b, c, d, x = tree
    for wiki in tree:
        baker.make(WikiUserPermission, user=user, wiki=wiki)
    with django_assert_num_queries(1):
        list(Wiki.objects.can_read(user))
    staff = baker.make(User, is_staff=True)
    with django_assert_num_queries(1):
        list(Wiki.objects.can_manage(staff))
