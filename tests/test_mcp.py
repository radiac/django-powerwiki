"""
Tests for the MCP server
"""

import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import app_settings, constants
from django_powerwiki.api import actions
from django_powerwiki.models import ApiKey, Page, Wiki, WikiApiPermission


User = get_user_model()
HEADERS = {"HTTP_ACCEPT": "application/json, text/event-stream"}

READ_TOOLS = {"help", "list_wikis", "list_pages", "search", "get_page"}
WRITE_TOOLS = {"create_page", "update_page"}


@pytest.fixture
def user(db):
    return User.objects.create_user(username="testuser", password="pass")


@pytest.fixture
def wiki(db):
    return baker.make(
        Wiki,
        slug_part="w",
        perm_read=constants.PERM_PUBLIC,
        perm_edit=constants.PERM_PUBLIC,
    )


def make_key(user, can_write=False, wikis=None):
    """
    Make a key, returning the raw key

    wikis is a list of (wiki, can_write) to restrict the key to specific wikis
    """
    raw, key_hash = ApiKey.generate()
    key = ApiKey.objects.create(
        user=user,
        name="k",
        key_hash=key_hash,
        all_wikis=wikis is None,
        can_write=can_write,
    )
    for wiki, wiki_can_write in wikis or []:
        baker.make(WikiApiPermission, api_key=key, wiki=wiki, can_write=wiki_can_write)
    return raw


def rpc(client, raw, method, params=None):
    headers = dict(HEADERS)
    if raw:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {raw}"
    return client.post(
        reverse("powerwiki:mcp"),
        data=json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        ),
        content_type="application/json",
        **headers,
    )


def tool_names(client, raw):
    tools = rpc(client, raw, "tools/list").json()["result"]["tools"]
    return {t["name"] for t in tools}


def call(client, raw, name, arguments=None):
    response = rpc(client, raw, "tools/call", {"name": name, "arguments": arguments})
    assert response.status_code == 200
    return response.json()["result"]


def data(result):
    """
    The decoded data from a successful tool result
    """
    assert result["isError"] is False, result
    return json.loads(result["content"][0]["text"])


def error(result):
    """
    The message from a failed tool result
    """
    assert result["isError"] is True, result
    return result["content"][0]["text"]


# Authentication


def test_unauthenticated__401(client, db):
    assert rpc(client, None, "tools/list").status_code == 401


def test_bad_key__401(client, db):
    assert rpc(client, "pwk_bad", "tools/list").status_code == 401


def test_inactive_user__401(client, user):
    raw = make_key(user)
    user.is_active = False
    user.save()
    assert rpc(client, raw, "tools/list").status_code == 401


def test_last_used_updated(client, user):
    raw = make_key(user)
    rpc(client, raw, "tools/list")
    assert ApiKey.objects.get().last_used_at is not None


# POWERWIKI_MCP


def test_mcp_disabled__404(client, user, settings):
    raw = make_key(user)
    settings.POWERWIKI_MCP = False
    assert rpc(client, raw, "tools/list").status_code == 404


def test_mcp_disabled__no_key_needed_to_get_404(client, db, settings):
    settings.POWERWIKI_MCP = False
    assert rpc(client, None, "tools/list").status_code == 404


def test_mcp_disabled__api_unaffected(client, user, settings):
    raw = make_key(user)
    settings.POWERWIKI_MCP = False
    response = client.get(
        reverse("powerwiki:api-wikis"), HTTP_AUTHORIZATION=f"Bearer {raw}"
    )
    assert response.status_code == 200


def test_api_disabled__mcp_unaffected(client, user, settings):
    raw = make_key(user)
    settings.POWERWIKI_API = False
    assert rpc(client, raw, "tools/list").status_code == 200


# Tool list


def test_tools_list__read_only_key__hides_write_tools(client, user):
    assert tool_names(client, make_key(user)) == READ_TOOLS


def test_tools_list__write_key__shows_all_tools(client, user):
    assert (
        tool_names(client, make_key(user, can_write=True)) == READ_TOOLS | WRITE_TOOLS
    )


def test_tools_list__key_for_wikis_with_write__shows_write_tools(client, user, wiki):
    """
    A key for specific wikis has no key-wide write flag; its wikis decide
    """
    raw = make_key(user, wikis=[(wiki, True)])
    assert tool_names(client, raw) == READ_TOOLS | WRITE_TOOLS


def test_tools_list__key_for_wikis_without_write__hides_write_tools(client, user, wiki):
    raw = make_key(user, wikis=[(wiki, False)])
    assert tool_names(client, raw) == READ_TOOLS


def test_write_tool__read_only_key__unknown(client, user, wiki):
    response = rpc(
        client,
        make_key(user),
        "tools/call",
        {"name": "create_page", "arguments": {}},
    )
    assert "error" in response.json()


# list_wikis


def test_list_wikis(client, user, wiki):
    found = data(call(client, make_key(user), "list_wikis"))
    assert [w["slug"] for w in found["results"]] == ["w"]
    assert found["next_offset"] is None


def test_list_wikis__hides_unreadable(client, user, wiki):
    baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    found = data(call(client, make_key(user), "list_wikis"))
    assert [w["slug"] for w in found["results"]] == ["w"]


def test_list_wikis__paged(client, user, wiki, monkeypatch):
    monkeypatch.setattr(actions, "LIST_LIMIT", 1)
    baker.make(Wiki, slug_part="x", title="X", perm_read=constants.PERM_PUBLIC)
    raw = make_key(user)
    first = data(call(client, raw, "list_wikis"))
    assert len(first["results"]) == 1
    assert first["next_offset"] == 1
    second = data(call(client, raw, "list_wikis", {"offset": 1}))
    assert len(second["results"]) == 1
    assert second["next_offset"] is None
    assert first["results"] != second["results"]


# list_pages


def test_list_pages(client, user, wiki):
    baker.make(Page, wiki=wiki, path="a", title="A")
    found = data(call(client, make_key(user), "list_pages", {"wiki_slug": "w"}))
    assert [p["path"] for p in found["results"]] == ["a"]
    assert found["next_offset"] is None


def test_list_pages__paged(client, user, wiki, monkeypatch):
    monkeypatch.setattr(actions, "LIST_LIMIT", 2)
    for path in ("a", "b", "c"):
        baker.make(Page, wiki=wiki, path=path)
    raw = make_key(user)
    first = data(call(client, raw, "list_pages", {"wiki_slug": "w"}))
    assert [p["path"] for p in first["results"]] == ["a", "b"]
    assert first["next_offset"] == 2
    second = data(
        call(
            client,
            raw,
            "list_pages",
            {"wiki_slug": "w", "offset": first["next_offset"]},
        )
    )
    assert [p["path"] for p in second["results"]] == ["c"]
    assert second["next_offset"] is None


def test_list_pages__missing_wiki__tool_error(client, user):
    result = call(client, make_key(user), "list_pages", {"wiki_slug": "nope"})
    assert "not found" in error(result)


def test_list_pages__key_for_other_wiki__tool_error(client, user, wiki):
    other = baker.make(Wiki, slug_part="o", perm_read=constants.PERM_PUBLIC)
    raw = make_key(user, wikis=[(other, False)])
    result = call(client, raw, "list_pages", {"wiki_slug": "w"})
    assert "not found" in error(result)


# search


def test_search(client, user, wiki):
    baker.make(Page, wiki=wiki, path="a", title="Zebra", content="stripes")
    baker.make(Page, wiki=wiki, path="b", title="Other", content="nothing")
    found = data(call(client, make_key(user), "search", {"query": "zebra"}))
    assert [r["path"] for r in found["results"]] == ["a"]
    assert found["results"][0]["wiki_slug"] == "w"
    assert "snippet" in found["results"][0]
    assert found["next_offset"] is None


def test_search__limit_and_offset(client, user, wiki):
    for path in ("a", "b", "c"):
        baker.make(Page, wiki=wiki, path=path, title="Zebra " + path)
    raw = make_key(user)
    first = data(call(client, raw, "search", {"query": "zebra", "limit": 2}))
    assert len(first["results"]) == 2
    assert first["next_offset"] == 2
    second = data(
        call(
            client,
            raw,
            "search",
            {"query": "zebra", "limit": 2, "offset": first["next_offset"]},
        )
    )
    assert len(second["results"]) == 1
    assert second["next_offset"] is None


def test_search__wiki_slugs(client, user, wiki):
    other = baker.make(Wiki, slug_part="o", perm_read=constants.PERM_PUBLIC)
    baker.make(Page, wiki=wiki, path="a", title="Zebra")
    baker.make(Page, wiki=other, path="b", title="Zebra")
    found = data(
        call(client, make_key(user), "search", {"query": "zebra", "wiki_slugs": ["o"]})
    )
    assert [r["wiki_slug"] for r in found["results"]] == ["o"]


def test_search__only_readable_wikis(client, user, wiki):
    secret = baker.make(Wiki, slug_part="secret", perm_read=constants.PERM_SU)
    baker.make(Page, wiki=secret, path="a", title="Zebra")
    found = data(call(client, make_key(user), "search", {"query": "zebra"}))
    assert found["results"] == []


# get_page


@pytest.fixture
def page(wiki):
    return baker.make(
        Page,
        wiki=wiki,
        path="a",
        title="A",
        content="# Heading\n\n[go](wiki:b)",
        markup_engine="markdown",
    )


def get_page(client, raw, **extra):
    return data(
        call(client, raw, "get_page", {"wiki_slug": "w", "page_path": "a", **extra})
    )


def test_get_page__default__content_only(client, user, page):
    found = get_page(client, make_key(user))
    assert found["content"] == page.content
    assert found["title"] == "A"
    assert found["markup_engine"] == "markdown"
    assert "html" not in found
    assert "outline" not in found


def test_get_page__html_alone__no_content(client, user, page):
    found = get_page(client, make_key(user), html=True)
    assert "<h1" in found["html"]
    assert "content" not in found


def test_get_page__html_and_content__both(client, user, page):
    found = get_page(client, make_key(user), html=True, content=True)
    assert "<h1" in found["html"]
    assert found["content"] == page.content


def test_get_page__content_false__no_content(client, user, page):
    found = get_page(client, make_key(user), content=False)
    assert "content" not in found


def test_get_page__html__links_are_absolute(client, user, page, wiki):
    baker.make(Page, wiki=wiki, path="b", title="B")
    found = get_page(client, make_key(user), html=True)
    assert 'href="http://testserver/' in found["html"]


def test_get_page__outline(client, user, page):
    found = get_page(client, make_key(user), outline=True)
    assert found["outline"] == [{"level": 1, "text": "Heading"}]
    assert found["content"] == page.content


def test_get_page__links(client, user, page, wiki):
    target = baker.make(Page, wiki=wiki, path="b", title="B")
    found = get_page(client, make_key(user))
    assert [link["path"] for link in found["links"]] == [target.path]


def test_get_page__missing__tool_error(client, user, wiki):
    result = call(
        client, make_key(user), "get_page", {"wiki_slug": "w", "page_path": "x"}
    )
    assert "not found" in error(result)


def test_outline_tool__removed(client, user):
    assert "get_page_outline" not in tool_names(client, make_key(user))


# create_page


def test_create_page(client, user, wiki):
    result = call(
        client,
        make_key(user, can_write=True),
        "create_page",
        {
            "wiki_slug": "w",
            "path": "a",
            "title": "A",
            "content": "hello",
            "markup_engine": "markdown",
        },
    )
    assert data(result) == {"path": "a", "title": "A"}
    assert Page.objects.get(wiki=wiki, path="a").content == "hello"


def test_create_page__markup_engine(client, user, wiki):
    call(
        client,
        make_key(user, can_write=True),
        "create_page",
        {
            "wiki_slug": "w",
            "path": "a",
            "title": "A",
            "content": "hello",
            "markup_engine": "plain",
        },
    )
    assert Page.objects.get(wiki=wiki, path="a").markup_engine == "plain"


def test_create_page__exists__tool_error(client, user, wiki, page):
    result = call(
        client,
        make_key(user, can_write=True),
        "create_page",
        {
            "wiki_slug": "w",
            "path": "a",
            "title": "A",
            "content": "x",
            "markup_engine": "markdown",
        },
    )
    assert "already exists" in error(result)


def test_create_page__wiki_key_cannot_write__tool_error(client, user, wiki):
    other = baker.make(
        Wiki,
        slug_part="o",
        perm_read=constants.PERM_PUBLIC,
        perm_edit=constants.PERM_PUBLIC,
    )
    raw = make_key(user, wikis=[(wiki, False), (other, True)])
    result = call(
        client,
        raw,
        "create_page",
        {
            "wiki_slug": "w",
            "path": "a",
            "title": "A",
            "content": "x",
            "markup_engine": "markdown",
        },
    )
    assert "No write access" in error(result)
    assert not Page.objects.filter(wiki=wiki).exists()

    result = call(
        client,
        raw,
        "create_page",
        {
            "wiki_slug": "o",
            "path": "a",
            "title": "A",
            "content": "x",
            "markup_engine": "markdown",
        },
    )
    assert data(result)["path"] == "a"


def test_create_page__user_cannot_edit__tool_error(client, user):
    read_only = baker.make(
        Wiki,
        slug_part="ro",
        perm_read=constants.PERM_PUBLIC,
        perm_edit=constants.PERM_SU,
    )
    result = call(
        client,
        make_key(user, can_write=True),
        "create_page",
        {
            "wiki_slug": "ro",
            "path": "a",
            "title": "A",
            "content": "x",
            "markup_engine": "markdown",
        },
    )
    assert "No write access" in error(result)
    assert not Page.objects.filter(wiki=read_only).exists()


# update_page


def update(client, raw, **arguments):
    return call(
        client, raw, "update_page", {"wiki_slug": "w", "path": "a", **arguments}
    )


def test_update_page(client, user, page):
    result = update(client, make_key(user, True), title="New", content="changed")
    assert data(result) == {"path": "a", "title": "New"}
    page.refresh_from_db()
    assert (page.title, page.content) == ("New", "changed")


def test_update_page__omitted_fields_kept(client, user, page):
    update(client, make_key(user, True), title="New")
    page.refresh_from_db()
    assert page.content == "# Heading\n\n[go](wiki:b)"
    assert page.markup_engine == "markdown"


def test_update_page__markup_engine_changed(client, user, page):
    update(client, make_key(user, True), markup_engine="plain")
    page.refresh_from_db()
    assert page.markup_engine == "plain"


def test_update_page__blank_markup_engine_kept(client, user, page):
    update(client, make_key(user, True), markup_engine="")
    page.refresh_from_db()
    assert page.markup_engine == "markdown"


def test_update_page__empty_content__deletes(client, user, page):
    result = update(client, make_key(user, True), content="")
    assert data(result) == {"deleted": True, "path": "a"}
    assert not Page.objects.filter(pk=page.pk).exists()


def test_update_page__locked__tool_error(client, user, page):
    page.is_locked = True
    page.save()
    result = update(client, make_key(user, True), content="x")
    assert "locked" in error(result)


def test_update_page__missing__tool_error(client, user, wiki):
    result = update(client, make_key(user, True), content="x")
    assert "not found" in error(result)


# Tool descriptions: the LLM only knows how to call a tool from what we tell it


def tool_definitions(client, raw):
    tools = rpc(client, raw, "tools/list").json()["result"]["tools"]
    return {t["name"]: t for t in tools}


def test_tools__every_argument_is_described(client, user):
    tools = tool_definitions(client, make_key(user, can_write=True))
    assert set(tools) == READ_TOOLS | WRITE_TOOLS
    for name, tool in tools.items():
        assert tool["description"], name
        for arg, schema in tool["inputSchema"]["properties"].items():
            assert schema.get("description"), f"{name}.{arg} has no description"


def test_tools__paging_is_explained(client, user):
    tools = tool_definitions(client, make_key(user))
    for name in ("list_wikis", "list_pages", "search"):
        properties = tools[name]["inputSchema"]["properties"]
        assert "next_offset" in properties["offset"]["description"], name
        assert "next_offset" in tools[name]["description"], name
        assert "null" in tools[name]["description"], name
    assert "limit" in tools["search"]["inputSchema"]["properties"]


def test_tools__get_page_explains_content_options(client, user):
    tool = tool_definitions(client, make_key(user))["get_page"]
    properties = tool["inputSchema"]["properties"]
    assert "default" in properties["content"]["description"].lower()
    assert "html" in properties["content"]["description"].lower()
    assert "content" in properties["html"]["description"]
    assert "level" in properties["outline"]["description"]


def test_tools__write_tools_explain_engine_and_delete(client, user):
    tools = tool_definitions(client, make_key(user, can_write=True))
    assert "markup_engine" in tools["create_page"]["inputSchema"]["properties"]
    assert (
        "DELETES"
        in tools["update_page"]["inputSchema"]["properties"]["content"]["description"]
    )


def test_tools__markup_engines_are_listed(client, user):
    tools = tool_definitions(client, make_key(user, can_write=True))
    for tool, arg in (
        ("create_page", "markup_engine"),
        ("update_page", "markup_engine"),
    ):
        description = tools[tool]["inputSchema"]["properties"][arg]["description"]
        for name in app_settings.MARKUP_ENGINES:
            assert f"'{name}'" in description, (tool, name)


# Required engine on create, and the engine of each wiki


def test_create_page__markup_engine_is_required(client, user, wiki):
    tools = tool_definitions(client, make_key(user, can_write=True))
    schema = tools["create_page"]["inputSchema"]
    assert "markup_engine" in schema["required"]
    assert "markup_engine" not in tools["update_page"]["inputSchema"].get(
        "required", []
    )


def test_create_page__without_markup_engine__rejected(client, user, wiki):
    response = rpc(
        client,
        make_key(user, can_write=True),
        "tools/call",
        {
            "name": "create_page",
            "arguments": {
                "wiki_slug": "w",
                "path": "a",
                "title": "A",
                "content": "x",
            },
        },
    )
    body = response.json()
    assert "error" in body or body["result"]["isError"] is True
    assert not Page.objects.filter(wiki=wiki).exists()


def test_create_page__unknown_markup_engine__tool_error(client, user, wiki):
    result = call(
        client,
        make_key(user, can_write=True),
        "create_page",
        {
            "wiki_slug": "w",
            "path": "a",
            "title": "A",
            "content": "x",
            "markup_engine": "nope",
        },
    )
    assert error(result)
    assert not Page.objects.filter(wiki=wiki).exists()


def test_list_wikis__has_default_markup_engine(client, user, wiki):
    wiki.markup_engine = "restructuredtext"
    wiki.save()
    found = data(call(client, make_key(user), "list_wikis"))
    assert found["results"][0]["markup_engine"] == "restructuredtext"


# help


def help_result(client, user):
    return data(call(client, make_key(user), "help"))


def test_help__read_only_key_can_use(client, user):
    assert "help" in tool_names(client, make_key(user))
    assert help_result(client, user)


def test_help__needs_no_arguments(client, user):
    tool = tool_definitions(client, make_key(user))["help"]
    assert not tool["inputSchema"].get("properties")


def test_help__describes_every_engine(client, user):
    engines = help_result(client, user)["engines"]
    assert [e["name"] for e in engines] == list(app_settings.MARKUP_ENGINES)
    for engine in engines:
        assert engine["label"]
        assert engine["description"]


def test_help__html_engine_follows_settings(client, user, settings):
    settings.POWERWIKI_ALLOWED_HTML = {
        "tags": {"p", "marquee"},
        "attributes": {},
        "url_schemes": {"https"},
    }
    engines = {e["name"]: e for e in help_result(client, user)["engines"]}
    assert "marquee" in engines["html"]["description"]


def test_help__explains_how_to_call_the_tools(client, user):
    found = help_result(client, user)
    assert "[[wiki:" in found["links"]
    assert "[[asset:" in found["links"]
    assert "[[index:" in found["links"]
    assert "/" in found["paths"]
    assert "next_offset" in found["paging"]
    for option in ("content", "html", "outline"):
        assert option in found["get_page"]
    assert "DELETES" in found["editing"]
    assert "list_wikis" in found["editing"]


def test_help__nesting_advice_only_when_nesting_enabled(client, user, settings):
    settings.POWERWIKI_NESTED = False
    assert "nesting" not in help_result(client, user)
    settings.POWERWIKI_NESTED = True
    assert "nesting" in help_result(client, user)


def test_instructions_and_write_tools__point_at_get_help_result(client, user):
    init = rpc(
        client,
        make_key(user, can_write=True),
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "t", "version": "1"},
        },
    ).json()["result"]
    assert "help" in init["instructions"]
    tools = tool_definitions(client, make_key(user, can_write=True))
    assert "help" in tools["create_page"]["description"]
    assert "help" in tools["update_page"]["description"]


# nested wikis


@pytest.fixture
def tree(db):
    kwargs = {"perm_read": constants.PERM_PUBLIC, "perm_edit": constants.PERM_PUBLIC}
    a = Wiki.objects.create(title="A", slug_part="a", **kwargs)
    b = Wiki.objects.create(title="B", slug_part="b", parent=a, **kwargs)
    return a, b


def test_nested__list_wikis__parent(client, user, tree):
    found = data(call(client, make_key(user), "list_wikis"))
    assert {w["slug"]: w["parent"] for w in found["results"]} == {"a": None, "a.b": "a"}


def test_nested__search__wiki_slugs_include_descendants(client, user, tree):
    a, b = tree
    for wiki in tree:
        baker.make(Page, wiki=wiki, path="p", title="Zebra", content="stripes")
    found = data(
        call(client, make_key(user), "search", {"query": "zebra", "wiki_slugs": ["a"]})
    )
    assert {r["wiki_slug"] for r in found["results"]} == {"a", "a.b"}


def test_nested__get_page(client, user, tree):
    a, b = tree
    baker.make(Page, wiki=b, path="p", title="P", content="hi")
    got = data(
        call(client, make_key(user), "get_page", {"wiki_slug": "a.b", "page_path": "p"})
    )
    assert got["wiki_slug"] == "a.b"


# Extending the server


def server_tool_names(server):
    return set(server._tools)


@pytest.fixture
def clean_extensions():
    """
    Put the server's tools and the help sections back as they were after a test
    """
    from django_powerwiki.mcp import help, server

    tools = dict(server._tools)
    sections = dict(help.sections)
    yield
    server._tools.clear()
    server._tools.update(tools)
    help.sections.clear()
    help.sections.update(sections)


def test_server__tool_added_by_app(client, user, clean_extensions):
    from django_powerwiki.mcp import server

    @server.tool(description="Plugin tool", read_only=True)
    def myapp_plugin(request):
        return "ok"

    assert "myapp_plugin" in tool_names(client, make_key(user))
    assert server_tool_names(server) == READ_TOOLS | WRITE_TOOLS | {"myapp_plugin"}


def test_server__duplicate_tool_name_rejected(clean_extensions):
    from django.core.exceptions import ImproperlyConfigured

    from django_powerwiki.mcp import server

    with pytest.raises(ImproperlyConfigured):

        @server.tool(description="Again", name="search", read_only=True)
        def another(request):
            return "no"


def test_help__section_added_by_app(client, user, clean_extensions):
    from django_powerwiki.mcp import help

    help.add("myapp_things", "How to use things")
    assert help_result(client, user)["myapp_things"] == "How to use things"


def test_help__section_function_called_each_time(client, user, clean_extensions):
    from django_powerwiki.mcp import help

    calls = []
    help.add("myapp_count", lambda: calls.append(1) or len(calls))
    assert help_result(client, user)["myapp_count"] == 1
    assert help_result(client, user)["myapp_count"] == 2


def test_help__section_function_can_leave_itself_out(client, user, clean_extensions):
    from django_powerwiki.mcp import help

    help.add("myapp_maybe", lambda: None)
    assert "myapp_maybe" not in help_result(client, user)


def test_help__app_sections_come_after_core(client, user, clean_extensions):
    from django_powerwiki.mcp import help

    help.add("myapp_things", "How to use things")
    assert list(help_result(client, user))[-1] == "myapp_things"


def test_help__duplicate_section_rejected(clean_extensions):
    from django.core.exceptions import ImproperlyConfigured

    from django_powerwiki.mcp import help

    with pytest.raises(ImproperlyConfigured):
        help.add("links", "Again")
