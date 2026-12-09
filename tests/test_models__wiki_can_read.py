"""
Wiki.objects.can_read() must agree with Wiki.can_read() for every kind of user
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Wiki, WikiUserPermission


User = get_user_model()

PERMS = [
    constants.PERM_PUBLIC,
    constants.PERM_USERS,
    constants.PERM_STAFF,
    constants.PERM_SU,
]


@pytest.fixture
def wikis(db):
    """One wiki per read permission level"""
    return {
        perm: baker.make(Wiki, slug_part=f"perm-{perm}", perm_read=perm)
        for perm in PERMS
    }


def slugs(qs):
    return {w.slug for w in qs}


def test_anonymous__public_only(wikis):
    assert slugs(Wiki.objects.can_read(AnonymousUser())) == {"perm-0"}


def test_user__public_and_users(wikis):
    user = baker.make(User, is_staff=False, is_superuser=False)
    assert slugs(Wiki.objects.can_read(user)) == {"perm-0", "perm-1"}


def test_staff__public_users_and_staff(wikis):
    user = baker.make(User, is_staff=True, is_superuser=False)
    assert slugs(Wiki.objects.can_read(user)) == {"perm-0", "perm-1", "perm-2"}


def test_superuser__everything(wikis):
    user = baker.make(User, is_staff=True, is_superuser=True)
    assert slugs(Wiki.objects.can_read(user)) == {
        "perm-0",
        "perm-1",
        "perm-2",
        "perm-3",
    }


def test_user_permission__grants_read_on_restricted_wiki(wikis):
    user = baker.make(User, is_staff=False, is_superuser=False)
    baker.make(WikiUserPermission, user=user, wiki=wikis[constants.PERM_SU])
    assert slugs(Wiki.objects.can_read(user)) == {"perm-0", "perm-1", "perm-3"}


def test_user_permission__without_edit__still_grants_read(wikis):
    user = baker.make(User, is_staff=False, is_superuser=False)
    baker.make(
        WikiUserPermission,
        user=user,
        wiki=wikis[constants.PERM_SU],
        can_edit=False,
        can_manage=False,
    )
    assert slugs(Wiki.objects.can_read(user)) == {"perm-0", "perm-1", "perm-3"}


def test_other_users_permission__ignored(wikis):
    user = baker.make(User, is_staff=False, is_superuser=False)
    other = baker.make(User, is_staff=False, is_superuser=False)
    baker.make(WikiUserPermission, user=other, wiki=wikis[constants.PERM_SU])
    assert slugs(Wiki.objects.can_read(user)) == {"perm-0", "perm-1"}


@pytest.mark.parametrize(
    "flags",
    [
        {"is_staff": False, "is_superuser": False},
        {"is_staff": True, "is_superuser": False},
        {"is_staff": True, "is_superuser": True},
    ],
)
def test_queryset_matches_instance_check(wikis, flags):
    user = baker.make(User, **flags)
    baker.make(WikiUserPermission, user=user, wiki=wikis[constants.PERM_STAFF])
    from_queryset = slugs(Wiki.objects.can_read(user))
    from_instance = {w.slug for w in Wiki.objects.all() if w.can_read(user)}
    assert from_queryset == from_instance
