"""
API keys page
"""

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import ApiKey, Wiki, WikiApiPermission


User = get_user_model()
URL_NAME = "powerwiki:api-keys"
API_ROOT = reverse("powerwiki:api-wikis").removesuffix("wikis/")


@pytest.fixture
def user(db):
    return baker.make(User)


@pytest.fixture
def logged_in(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki, slug_part="slug", title="Wiki", perm_read=constants.PERM_PUBLIC
    )


def formset_data(*rows, prefix="wiki_permissions"):
    data = {
        f"{prefix}-TOTAL_FORMS": str(len(rows)),
        f"{prefix}-INITIAL_FORMS": "0",
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }
    for i, (wiki, can_write) in enumerate(rows):
        data[f"{prefix}-{i}-wiki"] = str(wiki.pk)
        if can_write:
            data[f"{prefix}-{i}-can_write"] = "on"
    return data


def create(client, name="Key", mode="all", can_write=False, rows=()):
    data = {"action": "create", "name": name, "access_mode": mode}
    if can_write:
        data["can_write"] = "on"
    data.update(formset_data(*rows))
    return client.post(reverse(URL_NAME), data)


def test_page__anonymous__redirects_to_login(client, db):
    response = client.get(reverse(URL_NAME))
    assert response.status_code == 302
    assert "login" in response.url


def test_page__shows_api_root(logged_in, wiki):
    response = logged_in.get(reverse(URL_NAME))
    assert response.status_code == 200
    assert reverse("powerwiki:api-wikis").removesuffix("wikis/") in response.text
    assert "No API keys yet." in response.text


def test_create__all_wikis__read_only(logged_in, user):
    response = create(logged_in, name="Laptop")
    assert response.status_code == 302
    (key,) = ApiKey.objects.all()
    assert key.user == user
    assert key.name == "Laptop"
    assert key.can_write is False
    assert key.wiki_access is None


def test_create__all_wikis__write(logged_in):
    create(logged_in, can_write=True)
    assert ApiKey.objects.get().can_write is True


def test_create__shows_key_once_and_stores_only_hash(logged_in):
    response = logged_in.get(create(logged_in).url)
    raw = response.context["new_key"]
    assert raw.startswith("pwk_")
    assert raw in response.text
    assert ApiKey.objects.get().key_hash == ApiKey.hash_key(raw)
    assert raw not in ApiKey.objects.get().key_hash

    # Gone on the next view
    response = logged_in.get(reverse(URL_NAME))
    assert response.context["new_key"] is None
    assert raw not in response.text


def test_create__key_works_on_the_api(logged_in, wiki):
    raw = logged_in.get(create(logged_in).url).context["new_key"]
    response = logged_in.get(
        reverse("powerwiki:api-wikis"), HTTP_AUTHORIZATION=f"Bearer {raw}"
    )
    assert response.status_code == 200
    assert [w["slug"] for w in response.json()["results"]] == ["slug"]


def test_create__no_name__rejected(logged_in):
    response = create(logged_in, name="")
    assert response.status_code == 200
    assert not ApiKey.objects.exists()


def test_create__specific_wikis(logged_in, wiki):
    other = baker.make(Wiki, perm_read=constants.PERM_PUBLIC)
    response = create(logged_in, mode="specific", rows=[(wiki, True), (other, False)])
    assert response.status_code == 302
    key = ApiKey.objects.get()
    assert key.wiki_access == {wiki.pk: True, other.pk: False}
    assert key.can_write is False


def test_create__specific_wikis_ignores_all_wikis_write(logged_in, wiki):
    """Write access is set per wiki, not for the key"""
    create(logged_in, mode="specific", can_write=True, rows=[(wiki, False)])
    key = ApiKey.objects.get()
    assert key.can_write is False
    assert key.wiki_access == {wiki.pk: False}


def test_create__all_wikis_ignores_wiki_rows(logged_in, wiki):
    create(logged_in, mode="all", rows=[(wiki, True)])
    assert ApiKey.objects.get().wiki_access is None


def test_create__specific_with_no_wikis__rejected(logged_in):
    response = create(logged_in, mode="specific", rows=[])
    assert response.status_code == 200
    assert not ApiKey.objects.exists()
    assert "Add at least one wiki" in response.text


def test_create__specific_with_blank_row__rejected(logged_in):
    data = {"action": "create", "name": "Key", "access_mode": "specific"}
    data.update(formset_data())
    data["wiki_permissions-TOTAL_FORMS"] = "1"
    data["wiki_permissions-0-wiki"] = ""
    response = logged_in.post(reverse(URL_NAME), data)
    assert response.status_code == 200
    assert not ApiKey.objects.exists()


def test_create__specific_wiki_user_cannot_read__rejected(logged_in):
    secret = baker.make(Wiki, perm_read=constants.PERM_SU)
    response = create(logged_in, mode="specific", rows=[(secret, False)])
    assert response.status_code == 200
    assert not ApiKey.objects.exists()


def test_create__specific_same_wiki_twice__rejected(logged_in, wiki):
    response = create(logged_in, mode="specific", rows=[(wiki, False), (wiki, True)])
    assert response.status_code == 200
    assert not ApiKey.objects.exists()
    assert not WikiApiPermission.objects.exists()


def test_list__shows_own_keys_only(logged_in, user):
    baker.make(ApiKey, user=user, name="Mine")
    baker.make(ApiKey, name="Theirs")
    response = logged_in.get(reverse(URL_NAME))
    assert "Mine" in response.text
    assert "Theirs" not in response.text


def test_list__shows_access(logged_in, user, wiki):
    baker.make(ApiKey, user=user, name="Reader", all_wikis=True)
    baker.make(ApiKey, user=user, name="Writer", all_wikis=True, can_write=True)
    restricted = baker.make(ApiKey, user=user, name="Restricted")
    baker.make(WikiApiPermission, api_key=restricted, wiki=wiki, can_write=True)
    baker.make(ApiKey, user=user, name="Empty")
    text = logged_in.get(reverse(URL_NAME)).text
    assert "All wikis (read only)" in text
    assert "All wikis (read and write)" in text
    assert "Wiki (read and write)" in text
    assert "No wiki access" in text


def test_list__query_count_independent_of_key_count(logged_in, user, wiki):
    def count_queries():
        with CaptureQueriesContext(connection) as ctx:
            logged_in.get(reverse(URL_NAME))
        return len(ctx)

    def add_key():
        key = baker.make(ApiKey, user=user)
        baker.make(WikiApiPermission, api_key=key, wiki=wiki)

    add_key()
    one = count_queries()
    for _ in range(5):
        add_key()
    assert count_queries() == one


def test_delete__own_key(logged_in, user):
    key = baker.make(ApiKey, user=user)
    response = logged_in.post(
        reverse(URL_NAME), {"action": "delete", "key_id": str(key.pk)}
    )
    assert response.status_code == 302
    assert not ApiKey.objects.exists()


def test_delete__other_users_key__kept(logged_in):
    key = baker.make(ApiKey)
    logged_in.post(reverse(URL_NAME), {"action": "delete", "key_id": str(key.pk)})
    assert ApiKey.objects.filter(pk=key.pk).exists()


@pytest.mark.parametrize("key_id", ["", "abc", "1; drop"])
def test_delete__bad_id__ignored(logged_in, user, key_id):
    baker.make(ApiKey, user=user)
    response = logged_in.post(reverse(URL_NAME), {"action": "delete", "key_id": key_id})
    assert response.status_code == 302
    assert ApiKey.objects.count() == 1


def test_delete__stops_key_working(logged_in, user):
    raw, key_hash = ApiKey.generate()
    key = baker.make(ApiKey, user=user, key_hash=key_hash)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {raw}"}
    assert logged_in.get(reverse("powerwiki:api-wikis"), **headers).status_code == 200
    logged_in.post(reverse(URL_NAME), {"action": "delete", "key_id": str(key.pk)})
    assert logged_in.get(reverse("powerwiki:api-wikis"), **headers).status_code == 401


def test_links__index_and_wiki_sidebar(logged_in, wiki):
    url = reverse(URL_NAME)
    assert url in logged_in.get(reverse("powerwiki:index")).text
    assert url in logged_in.get(reverse("powerwiki:wiki-pages", args=[wiki.slug])).text


def test_links__not_shown_to_anonymous(client, wiki):
    url = reverse(URL_NAME)
    assert url not in client.get(reverse("powerwiki:index")).text


# POWERWIKI_API setting


def test_api_disabled__keys_page__404(logged_in, settings):
    settings.POWERWIKI_API = False
    settings.POWERWIKI_MCP = False
    assert logged_in.get(reverse(URL_NAME)).status_code == 404
    assert logged_in.post(reverse(URL_NAME), {"action": "create"}).status_code == 404


def test_api_disabled__links_hidden(logged_in, wiki, settings):
    settings.POWERWIKI_API = False
    settings.POWERWIKI_MCP = False
    url = reverse(URL_NAME)
    assert url not in logged_in.get(reverse("powerwiki:index")).text
    assert (
        url not in logged_in.get(reverse("powerwiki:wiki-pages", args=[wiki.slug])).text
    )


def test_api_disabled__key_stops_working_then_resumes(logged_in, user, settings):
    raw, key_hash = ApiKey.generate()
    baker.make(ApiKey, user=user, key_hash=key_hash)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {raw}"}
    url = reverse("powerwiki:api-wikis")

    settings.POWERWIKI_API = False
    assert logged_in.get(url, **headers).status_code == 404
    assert ApiKey.objects.count() == 1

    settings.POWERWIKI_API = True
    assert logged_in.get(url, **headers).status_code == 200


def test_api_disabled__no_key_needed_to_get_404(client, db, settings):
    settings.POWERWIKI_API = False
    assert client.get(reverse("powerwiki:api-wikis")).status_code == 404


def test_mcp_disabled__api_enabled__keys_page_works(logged_in, settings):
    settings.POWERWIKI_MCP = False
    assert logged_in.get(reverse(URL_NAME)).status_code == 200


def test_api_disabled__mcp_enabled__keys_page_works(logged_in, wiki, settings):
    settings.POWERWIKI_API = False
    response = logged_in.get(reverse(URL_NAME))
    assert response.status_code == 200
    assert reverse(URL_NAME) in logged_in.get(reverse("powerwiki:index")).text


def test_api_and_mcp_disabled__keys_page__404(logged_in, wiki, settings):
    settings.POWERWIKI_API = False
    settings.POWERWIKI_MCP = False
    assert logged_in.get(reverse(URL_NAME)).status_code == 404
    assert reverse(URL_NAME) not in logged_in.get(reverse("powerwiki:index")).text


def test_page_shows_api_and_mcp_urls(logged_in):
    response = logged_in.get(reverse(URL_NAME))
    assert (
        "http://testserver" + reverse("powerwiki:api-wikis").removesuffix("wikis/")
        in response.text
    )
    assert "http://testserver" + reverse("powerwiki:mcp") in response.text


def test_page__mcp_disabled__hides_mcp_url(logged_in, settings):
    settings.POWERWIKI_MCP = False
    response = logged_in.get(reverse(URL_NAME))
    assert reverse("powerwiki:mcp") not in response.text
    assert API_ROOT in response.text


def test_page__api_disabled__hides_api_url(logged_in, settings):
    settings.POWERWIKI_API = False
    response = logged_in.get(reverse(URL_NAME))
    assert API_ROOT not in response.text
    assert reverse("powerwiki:mcp") in response.text
