"""
Wiki.can_read/can_edit/can_manage for the different kinds of user
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.decorators import manage_required
from django_powerwiki.models import Wiki, WikiUserPermission

User = get_user_model()


def make_user(**kwargs):
    kwargs.setdefault("is_staff", False)
    kwargs.setdefault("is_superuser", False)
    return baker.make(User, **kwargs)


@pytest.fixture
def locked_wiki(db):
    """A wiki nobody has general access to"""
    return baker.make(
        Wiki,
        slug_part="locked",
        perm_read=constants.PERM_SU,
        perm_edit=constants.PERM_SU,
        perm_manage=constants.PERM_SU,
    )


def test_user_permission__defaults(locked_wiki):
    perm = WikiUserPermission.objects.create(user=make_user(), wiki=locked_wiki)
    assert perm.can_edit is False
    assert perm.can_manage is False


def test_wiki__perm_manage_defaults_to_superusers_only(db):
    wiki = Wiki.objects.create(title="Wiki", slug_part="wiki")
    assert wiki.perm_manage == constants.PERM_SU


def test_manage_perm_choices__superuser_and_staff_only():
    assert [value for value, _ in constants.MANAGE_PERM_CHOICES] == [
        constants.PERM_SU,
        constants.PERM_STAFF,
    ]


class TestInstanceChecks:
    def test_no_permission__nothing(self, locked_wiki):
        user = make_user()
        assert not locked_wiki.can_read(user)
        assert not locked_wiki.can_edit(user)
        assert not locked_wiki.can_manage(user)

    def test_anonymous__nothing(self, locked_wiki):
        user = AnonymousUser()
        assert not locked_wiki.can_read(user)
        assert not locked_wiki.can_edit(user)
        assert not locked_wiki.can_manage(user)

    def test_permission_row__grants_read_only(self, locked_wiki):
        user = make_user()
        WikiUserPermission.objects.create(user=user, wiki=locked_wiki)
        assert locked_wiki.can_read(user)
        assert not locked_wiki.can_edit(user)
        assert not locked_wiki.can_manage(user)

    def test_can_edit__grants_read_and_edit(self, locked_wiki):
        user = make_user()
        WikiUserPermission.objects.create(user=user, wiki=locked_wiki, can_edit=True)
        assert locked_wiki.can_read(user)
        assert locked_wiki.can_edit(user)
        assert not locked_wiki.can_manage(user)

    def test_can_manage__grants_manage(self, locked_wiki):
        user = make_user()
        WikiUserPermission.objects.create(user=user, wiki=locked_wiki, can_manage=True)
        assert locked_wiki.can_read(user)
        assert locked_wiki.can_manage(user)

    def test_other_users_permission__ignored(self, locked_wiki):
        WikiUserPermission.objects.create(
            user=make_user(), wiki=locked_wiki, can_edit=True, can_manage=True
        )
        user = make_user()
        assert not locked_wiki.can_read(user)

    def test_superuser__can_manage(self, locked_wiki):
        assert locked_wiki.can_manage(make_user(is_superuser=True, is_staff=True))

    def test_staff__cannot_manage_superuser_only_wiki(self, locked_wiki):
        assert not locked_wiki.can_manage(make_user(is_staff=True))

    def test_staff__can_manage_when_perm_manage_is_staff(self, locked_wiki):
        locked_wiki.perm_manage = constants.PERM_STAFF
        locked_wiki.save()
        assert locked_wiki.can_manage(make_user(is_staff=True))
        assert not locked_wiki.can_manage(make_user())


class TestManageRequired:
    @staticmethod
    def call(wiki, user):
        request = RequestFactory().get("/")
        request.user = user

        @manage_required
        def view(request, wiki):
            return "ok"

        return view(request, wiki)

    def test_manager__allowed(self, locked_wiki):
        user = make_user()
        WikiUserPermission.objects.create(user=user, wiki=locked_wiki, can_manage=True)
        assert self.call(locked_wiki, user) == "ok"

    def test_authenticated_non_manager__permission_denied(self, locked_wiki):
        with pytest.raises(PermissionDenied):
            self.call(locked_wiki, make_user())

    def test_anonymous__redirected_to_login(self, locked_wiki):
        response = self.call(locked_wiki, AnonymousUser())
        assert response.status_code == 302
        assert "login" in response.url
