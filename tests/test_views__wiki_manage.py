"""
Wiki create and settings views
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Wiki, WikiUserPermission


User = get_user_model()


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki, slug_part="slug", title="Wiki", perm_read=constants.PERM_PUBLIC
    )


@pytest.fixture
def user(db):
    return baker.make(User)


@pytest.fixture
def staff(db):
    return baker.make(User, is_staff=True)


@pytest.fixture
def superuser(db):
    return baker.make(User, is_staff=True, is_superuser=True)


def settings_url(wiki):
    return reverse("powerwiki:wiki-settings", args=[wiki.slug])


def formset_data(prefix="user_permissions", rows=(), initial=0):
    data = {
        f"{prefix}-TOTAL_FORMS": len(rows),
        f"{prefix}-INITIAL_FORMS": initial,
        f"{prefix}-MIN_NUM_FORMS": 0,
        f"{prefix}-MAX_NUM_FORMS": 1000,
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"{prefix}-{i}-{key}"] = value
    return data


def wiki_data(wiki, **overrides):
    data = {
        "title": wiki.title,
        "slug_part": wiki.slug_part,
        "description": "",
        "perm_read": wiki.perm_read,
        "perm_edit": wiki.perm_edit,
        "perm_manage": wiki.perm_manage,
        "markup_engine": wiki.markup_engine,
    }
    data.update(overrides)
    return data


#
# Settings: access
#


def test_settings__anonymous__redirected_to_login(client, wiki):
    response = client.get(settings_url(wiki))
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_settings__user_without_manage__403(client, wiki, user):
    client.force_login(user)
    assert client.get(settings_url(wiki)).status_code == 403


def test_settings__edit_permission_is_not_manage__403(client, wiki, user):
    baker.make(WikiUserPermission, wiki=wiki, user=user, can_edit=True)
    client.force_login(user)
    assert client.get(settings_url(wiki)).status_code == 403


def test_settings__staff_on_superuser_only_wiki__403(client, wiki, staff):
    client.force_login(staff)
    assert client.get(settings_url(wiki)).status_code == 403


def test_settings__staff_on_staff_managed_wiki__200(client, wiki, staff):
    wiki.perm_manage = constants.PERM_STAFF
    wiki.save()
    client.force_login(staff)
    assert client.get(settings_url(wiki)).status_code == 200


def test_settings__user_with_manage_permission__200(client, wiki, user):
    baker.make(WikiUserPermission, wiki=wiki, user=user, can_manage=True)
    client.force_login(user)
    assert client.get(settings_url(wiki)).status_code == 200


def test_settings__superuser__200(client, wiki, superuser):
    client.force_login(superuser)
    assert client.get(settings_url(wiki)).status_code == 200


def test_settings__unknown_wiki__404(client, superuser):
    client.force_login(superuser)
    assert (
        client.get(reverse("powerwiki:wiki-settings", args=["nope"])).status_code == 404
    )


def test_settings__post_without_manage__403_and_unchanged(client, wiki, user):
    client.force_login(user)
    response = client.post(
        settings_url(wiki),
        {**wiki_data(wiki, title="Hacked"), **formset_data()},
    )
    assert response.status_code == 403
    wiki.refresh_from_db()
    assert wiki.title == "Wiki"


#
# Settings: content and saving
#


def test_settings__get__form_has_no_can_read_field(client, wiki, superuser):
    client.force_login(superuser)
    response = client.get(settings_url(wiki))
    html = response.content.decode()
    assert "can_manage" in html
    assert "can_edit" in html
    assert "can_read" not in html


def test_settings__post__updates_wiki(client, wiki, superuser):
    client.force_login(superuser)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki, title="Renamed", perm_manage=constants.PERM_STAFF),
            **formset_data(),
        },
    )
    assert response.status_code == 302
    assert response["Location"] == wiki.get_absolute_url()
    wiki.refresh_from_db()
    assert wiki.title == "Renamed"
    assert wiki.perm_manage == constants.PERM_STAFF


def test_settings__post__adds_user_permission(client, wiki, superuser, user):
    client.force_login(superuser)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki),
            **formset_data(rows=[{"user": user.pk, "can_edit": "on"}]),
        },
    )
    assert response.status_code == 302
    perm = WikiUserPermission.objects.get(wiki=wiki, user=user)
    assert perm.can_edit is True
    assert perm.can_manage is False


def test_settings__post__removes_user_permission(client, wiki, superuser, user):
    perm = baker.make(WikiUserPermission, wiki=wiki, user=user)
    client.force_login(superuser)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki),
            **formset_data(
                rows=[
                    {"id": perm.pk, "wiki": wiki.pk, "user": user.pk, "DELETE": "on"}
                ],
                initial=1,
            ),
        },
    )
    assert response.status_code == 302
    assert not WikiUserPermission.objects.filter(pk=perm.pk).exists()


def test_settings__post_invalid__nothing_saved(client, wiki, superuser, user):
    other = baker.make(Wiki, slug_part="other")
    client.force_login(superuser)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki, title="Renamed", slug_part=other.slug_part),
            **formset_data(rows=[{"user": user.pk, "can_edit": "on"}]),
        },
    )
    assert response.status_code == 200
    wiki.refresh_from_db()
    assert wiki.title == "Wiki"
    assert not WikiUserPermission.objects.filter(wiki=wiki).exists()


@pytest.mark.parametrize("perm", [constants.PERM_PUBLIC, constants.PERM_USERS])
def test_settings__post_open_manage_permission__rejected(client, wiki, superuser, perm):
    """Managing a wiki can never be opened up to all users or the public"""
    client.force_login(superuser)
    response = client.post(
        settings_url(wiki),
        {**wiki_data(wiki, perm_manage=perm), **formset_data()},
    )
    assert response.status_code == 200
    wiki.refresh_from_db()
    assert wiki.perm_manage == constants.PERM_SU


def test_settings__staff_manager_cannot_reach_superuser_only_wiki_via_post(
    client, wiki, staff
):
    client.force_login(staff)
    response = client.post(
        settings_url(wiki),
        {**wiki_data(wiki, perm_manage=constants.PERM_STAFF), **formset_data()},
    )
    assert response.status_code == 403
    wiki.refresh_from_db()
    assert wiki.perm_manage == constants.PERM_SU


#
# Create
#


def create_url():
    return reverse("powerwiki:wiki-add")


def test_create__anonymous__redirected_to_login(client, db):
    response = client.get(create_url())
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_create__user__403(client, user):
    client.force_login(user)
    assert client.get(create_url()).status_code == 403


def test_create__staff__200(client, staff):
    client.force_login(staff)
    assert client.get(create_url()).status_code == 200


def test_create__post__creates_wiki_and_redirects(client, staff):
    client.force_login(staff)
    response = client.post(create_url(), create_data())
    wiki = Wiki.objects.get(slug="new")
    assert response.status_code == 302
    assert response["Location"] == wiki.get_absolute_url()


def create_data(**overrides):
    data = {
        "title": "New",
        "slug_part": "new",
        "description": "",
        "perm_read": constants.PERM_USERS,
        "perm_edit": constants.PERM_USERS,
        "markup_engine": "markdown",
    }
    data.update(overrides)
    return data


def test_create__form_has_no_manage_permission_field(client, staff):
    client.force_login(staff)
    html = client.get(create_url()).content.decode()
    assert "perm_manage" not in html


def test_create__by_staff__wiki_managed_by_staff(client, staff):
    client.force_login(staff)
    client.post(create_url(), create_data())
    wiki = Wiki.objects.get(slug="new")
    assert wiki.perm_manage == constants.PERM_STAFF
    assert wiki.can_manage(staff)
    assert client.get(settings_url(wiki)).status_code == 200


def test_create__by_superuser__wiki_managed_by_superuser(client, superuser, staff):
    client.force_login(superuser)
    client.post(create_url(), create_data())
    wiki = Wiki.objects.get(slug="new")
    assert wiki.perm_manage == constants.PERM_SU
    assert not wiki.can_manage(staff)


@pytest.mark.parametrize("perm", [constants.PERM_PUBLIC, constants.PERM_USERS])
def test_create__posted_manage_permission__ignored(client, staff, perm):
    client.force_login(staff)
    client.post(create_url(), create_data(perm_manage=perm))
    assert Wiki.objects.get(slug="new").perm_manage == constants.PERM_STAFF


def test_create__post_duplicate_slug__rerenders(client, staff, wiki):
    client.force_login(staff)
    response = client.post(
        create_url(), create_data(title="Dupe", slug_part=wiki.slug_part)
    )
    assert response.status_code == 200
    assert Wiki.objects.filter(slug=wiki.slug).count() == 1


def test_create__post_as_user__403_and_nothing_created(client, user):
    client.force_login(user)
    response = client.post(create_url(), {"title": "New", "slug_part": "new"})
    assert response.status_code == 403
    assert not Wiki.objects.filter(slug="new").exists()


#
# Links to the views
#


def test_index__staff__shows_add_wiki(client, wiki, staff):
    client.force_login(staff)
    assert create_url() in client.get(reverse("powerwiki:index")).content.decode()


def test_index__user__no_add_wiki(client, wiki, user):
    client.force_login(user)
    assert create_url() not in client.get(reverse("powerwiki:index")).content.decode()


def test_show__manager__sees_settings_link(client, wiki, superuser):
    client.force_login(superuser)
    response = client.get(reverse("powerwiki:page", args=[wiki.slug]))
    assert settings_url(wiki) in response.content.decode()


def test_show__non_manager__no_settings_link(client, wiki, user):
    client.force_login(user)
    response = client.get(reverse("powerwiki:page", args=[wiki.slug]))
    assert settings_url(wiki) not in response.content.decode()


def test_show__anonymous__no_settings_link(client, wiki):
    response = client.get(reverse("powerwiki:page", args=[wiki.slug]))
    assert settings_url(wiki) not in response.content.decode()


#
# Settings: who can be given access
#


def offered_users(response):
    """
    The users offered by the settings form's user dropdown
    """
    return set(response.context["formset"].forms[0].fields["user"].queryset)


@pytest.fixture
def manager(db, wiki):
    """A user who is not staff, who can manage the wiki"""
    manager = baker.make(User)
    baker.make(WikiUserPermission, wiki=wiki, user=manager, can_manage=True)
    return manager


def test_settings__staff__offered_every_user(client, wiki, staff, user):
    client.force_login(staff)
    wiki.perm_manage = constants.PERM_STAFF
    wiki.save()
    assert user in offered_users(client.get(settings_url(wiki)))


def test_settings__superuser__offered_every_user(client, wiki, superuser, user):
    client.force_login(superuser)
    assert user in offered_users(client.get(settings_url(wiki)))


def test_settings__manager__offered_only_users_with_access(
    client, wiki, manager, staff, superuser, user
):
    granted = baker.make(User)
    baker.make(WikiUserPermission, wiki=wiki, user=granted)
    other_wiki = baker.make(Wiki, slug_part="other")
    elsewhere = baker.make(User)
    baker.make(WikiUserPermission, wiki=other_wiki, user=elsewhere)

    client.force_login(manager)
    offered = offered_users(client.get(settings_url(wiki)))

    assert offered == {manager, granted, staff, superuser}
    assert user not in offered
    assert elsewhere not in offered


def test_settings__manager__list_users__offered_every_user(
    client, wiki, manager, user, settings
):
    settings.POWERWIKI_LIST_USERS = True
    client.force_login(manager)
    assert user in offered_users(client.get(settings_url(wiki)))


def test_settings__manager__list_users__can_grant_access_to_any_user(
    client, wiki, manager, user, settings
):
    settings.POWERWIKI_LIST_USERS = True
    client.force_login(manager)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki),
            **formset_data(rows=[{"user": user.pk, "can_edit": "on"}]),
        },
    )
    assert response.status_code == 302
    assert WikiUserPermission.objects.get(wiki=wiki, user=user).can_edit is True


def test_settings__manager__user_dropdown_has_no_duplicates(
    client, wiki, manager, staff
):
    """A staff user with an explicit grant is still only listed once"""
    baker.make(WikiUserPermission, wiki=wiki, user=staff)
    client.force_login(manager)
    queryset = (
        client.get(settings_url(wiki))
        .context["formset"]
        .forms[0]
        .fields["user"]
        .queryset
    )
    assert list(queryset).count(staff) == 1


def test_settings__manager__cannot_grant_access_to_other_users(
    client, wiki, manager, user
):
    client.force_login(manager)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki),
            **formset_data(rows=[{"user": user.pk, "can_edit": "on"}]),
        },
    )
    assert response.status_code == 200
    assert not WikiUserPermission.objects.filter(wiki=wiki, user=user).exists()


def test_settings__manager__can_grant_access_to_staff(client, wiki, manager, staff):
    client.force_login(manager)
    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki),
            **formset_data(rows=[{"user": staff.pk, "can_edit": "on"}]),
        },
    )
    assert response.status_code == 302
    assert WikiUserPermission.objects.get(wiki=wiki, user=staff).can_edit is True


def test_settings__manager__can_change_and_remove_existing_grants(
    client, wiki, manager
):
    granted = baker.make(User)
    perm = baker.make(WikiUserPermission, wiki=wiki, user=granted)
    own = WikiUserPermission.objects.get(wiki=wiki, user=manager)
    client.force_login(manager)

    response = client.post(
        settings_url(wiki),
        {
            **wiki_data(wiki),
            **formset_data(
                rows=[
                    {
                        "id": own.pk,
                        "wiki": wiki.pk,
                        "user": manager.pk,
                        "can_manage": "on",
                    },
                    {
                        "id": perm.pk,
                        "wiki": wiki.pk,
                        "user": granted.pk,
                        "can_edit": "on",
                    },
                ],
                initial=2,
            ),
        },
    )
    assert response.status_code == 302
    perm.refresh_from_db()
    assert perm.can_edit is True


def test_settings__manager__page_does_not_list_other_usernames(
    client, wiki, manager, user
):
    client.force_login(manager)
    response = client.get(settings_url(wiki))
    assert user.get_username() not in response.text
