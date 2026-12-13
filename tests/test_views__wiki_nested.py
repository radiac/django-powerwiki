"""
Nested wikis: urls, views and forms
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from model_bakery import baker

from django_powerwiki import constants, forms
from django_powerwiki.models import Page, Wiki, WikiUserPermission


User = get_user_model()


@pytest.fixture
def tree(db):
    """Everything public: a > a.b > a.b.c, and a separate root x"""
    kwargs = {"perm_read": constants.PERM_PUBLIC, "perm_manage": constants.PERM_STAFF}
    a = Wiki.objects.create(title="A", slug_part="a", **kwargs)
    b = Wiki.objects.create(title="B", slug_part="b", parent=a, **kwargs)
    c = Wiki.objects.create(title="C", slug_part="c", parent=b, **kwargs)
    x = Wiki.objects.create(title="X", slug_part="x", **kwargs)
    return a, b, c, x


@pytest.fixture
def staff(db):
    return baker.make(User, is_staff=True)


@pytest.fixture
def superuser(db):
    return baker.make(User, is_staff=True, is_superuser=True)


# URLs


def test_url__dotted_slug__resolves_to_nested_wiki(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=b, path="guide/setup", title="Setup", content="Hello")
    response = client.get("/wiki/a.b/guide/setup/")
    assert response.status_code == 200
    assert response.context["page"].wiki == b


def test_url__nested_wiki_front_page(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=c, path="index", title="Home", content="Welcome")
    response = client.get("/wiki/a.b.c/")
    assert response.status_code == 200
    assert response.context["page"].title == "Home"


@pytest.mark.parametrize("url", ["/wiki/a.b.c/_pages/", "/wiki/a.b.c/_assets/"])
def test_url__nested_wiki_listings(client, tree, url):
    assert client.get(url).status_code == 200


def test_url__dotted_slug_any_case(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=b, path="index", title="Home", content="x")
    assert client.get("/wiki/A.B/").status_code == 200


def test_url__unknown_nested_wiki__404(client, tree):
    assert client.get("/wiki/a.nope/").status_code == 404


def test_url__child_is_not_reachable_by_its_plain_slug(client, tree):
    assert client.get("/wiki/b/").status_code == 404


def test_url__sibling_slugs_dont_collide(client, tree):
    a, b, c, x = tree
    other = Wiki.objects.create(
        title="Other B", slug_part="b", parent=x, perm_read=constants.PERM_PUBLIC
    )
    Page.objects.create(wiki=other, path="index", title="Other B home", content="x")
    response = client.get("/wiki/x.b/")
    assert response.context["page"].wiki == other


def test_url__edit_page_in_nested_wiki(client, tree, superuser):
    client.force_login(superuser)
    assert client.get("/wiki/a.b/new-page/_edit/").status_code == 200


def test_links__relative_link_in_nested_wiki(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=b, path="other", title="Other", content="x")
    page = Page.objects.create(wiki=b, path="p", title="P", content="[Link](other)")
    html = page.render_content(AnonymousUser())
    assert 'href="/wiki/a.b/other/"' in html


def test_links__wiki_link_to_other_nested_wiki(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=c, path="target", title="Target", content="x")
    page = Page.objects.create(
        wiki=x, path="p", title="P", content="[[wiki:a.b.c:target]]"
    )
    html = page.render_content(AnonymousUser())
    assert 'href="/wiki/a.b.c/target/"' in html
    assert "data-missing" not in html


# Index


def test_index__lists_as_tree(client, tree):
    response = client.get(reverse("powerwiki:index"))
    wikis = response.context["active_wikis"]
    assert [(w.slug, w.tree_depth) for w in wikis] == [
        ("a", 0),
        ("a.b", 1),
        ("a.b.c", 2),
        ("x", 0),
    ]
    assert "--powerwiki-depth: 2" in response.content.decode()


def test_index__siblings_ordered_by_title_not_slug(db, client):
    root = Wiki.objects.create(title="Root", slug_part="root", perm_read=0)
    # "-" sorts before "." so ordering by slug would split the tree
    Wiki.objects.create(title="Dash", slug_part="r-dash", perm_read=0)
    Wiki.objects.create(title="Child", slug_part="child", parent=root, perm_read=0)
    wikis = client.get(reverse("powerwiki:index")).context["active_wikis"]
    assert [w.slug for w in wikis] == ["r-dash", "root", "root.child"]


def test_index__child_whose_parent_is_unreadable__listed_as_root(client, db):
    parent = Wiki.objects.create(title="Hidden", slug_part="hidden")
    Wiki.objects.create(title="Open", slug_part="open", parent=parent, perm_read=0)
    wikis = client.get(reverse("powerwiki:index")).context["active_wikis"]
    assert [(w.slug, w.tree_depth) for w in wikis] == [("hidden.open", 0)]


def test_index__not_nested__no_indent(client, db):
    Wiki.objects.create(title="A", slug_part="a", perm_read=0)
    html = client.get(reverse("powerwiki:index")).content.decode()
    assert "--powerwiki-depth" not in html


# Search


def test_search__wiki__includes_nested_wikis_by_default(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=a, path="p", title="A page", content="needle")
    Page.objects.create(wiki=c, path="p", title="C page", content="needle")
    Page.objects.create(wiki=x, path="p", title="X page", content="needle")
    response = client.get("/wiki/a/_search/", {"q": "needle"})
    assert {p.wiki.slug for p in response.context["pages"]} == {"a", "a.b.c"}


def test_search__nested_wiki__does_not_include_parent(client, tree):
    a, b, c, x = tree
    Page.objects.create(wiki=a, path="p", title="A page", content="needle")
    Page.objects.create(wiki=c, path="p", title="C page", content="needle")
    response = client.get("/wiki/a.b/_search/", {"q": "needle"})
    assert {p.wiki.slug for p in response.context["pages"]} == {"a.b.c"}


def test_search__default_skips_unreadable_nested_wikis(client, tree):
    a, b, c, x = tree
    b.perm_read = constants.PERM_SU
    b.save()
    Page.objects.create(wiki=a, path="p", title="A page", content="needle")
    Page.objects.create(wiki=c, path="p", title="C page", content="needle")
    response = client.get("/wiki/a/_search/", {"q": "needle"})
    assert response.status_code == 200
    assert {p.wiki.slug for p in response.context["pages"]} == {"a", "a.b.c"}


def test_search__archived_nested_wiki__goes_in_archived_list(client, tree):
    a, b, c, x = tree
    b.archived = True
    b.save()
    Page.objects.create(wiki=b, path="p", title="B page", content="needle")
    response = client.get("/wiki/a/_search/", {"q": "needle"})
    assert {p.wiki.slug for p in response.context["pages"]} == {"a.b"}


def checkbox_html(wikis=None):
    form = forms.SearchForm(available_wikis=wikis or Wiki.objects.all())
    return str(form["active_wikis"])


def test_search_form__nests_child_wikis_in_child_divs(tree):
    from bs4 import BeautifulSoup

    a, b, c, x = tree
    soup = BeautifulSoup(checkbox_html(), "html.parser")
    container = soup.find(id="id_active_wikis")

    def values(div):
        return [i["value"] for i in div.find_all("input")]

    top = container.find_all("div", recursive=False)
    # a, then a's children together, then x
    assert [d.get("class") for d in top] == [None, ["powerwiki__child"], None]
    assert values(top[0]) == [str(a.pk)]
    assert values(top[1]) == [str(b.pk), str(c.pk)]
    assert values(top[2]) == [str(x.pk)]

    # b's child, c, is nested again inside the first child div
    inner = top[1].find_all("div", recursive=False)
    assert [d.get("class") for d in inner] == [None, ["powerwiki__child"]]
    assert values(inner[1]) == [str(c.pk)]


def test_search_form__child_divs_balanced(tree):
    html = checkbox_html()
    assert html.count("<div") == html.count("</div>")


def test_search_form__ending_on_a_nested_wiki__closes_every_level(tree):
    a, b, c, x = tree
    html = checkbox_html(Wiki.objects.exclude(pk=x.pk))
    assert html.count("<div") == html.count("</div>")
    assert html.count("powerwiki__child") == 2


def test_search_form__widget_items__open_and_close_by_depth(tree):
    a, b, c, x = tree
    form = forms.SearchForm(available_wikis=Wiki.objects.all())
    field = form["active_wikis"]
    items = field.field.widget.get_context(field.html_name, field.value(), {})[
        "widget"
    ]["items"]
    assert [(o["label"] if o else None, delta) for o, delta in items] == [
        ("A", 0),
        ("B", 1),
        ("C", 1),
        (None, -1),
        (None, -1),
        ("X", 0),
    ]


def test_search_form__no_nesting__no_child_divs(db):
    Wiki.objects.create(title="One", slug_part="one")
    Wiki.objects.create(title="Two", slug_part="two")
    assert "powerwiki__child" not in checkbox_html()


def test_search_form__labels_are_just_titles(tree):
    assert "\u2003" not in checkbox_html()


def test_search_form__orphaned_wiki_is_shown_at_the_top(db):
    hidden = Wiki.objects.create(title="Hidden", slug_part="hidden")
    Wiki.objects.create(title="Open", slug_part="open", parent=hidden)
    html = checkbox_html(Wiki.objects.filter(slug="hidden.open"))
    assert "powerwiki__child" not in html


def test_parent_field__indents_labels_with_spaces(tree, superuser, settings):
    settings.POWERWIKI_NESTED = True
    form = forms.WikiCreateForm(user=superuser)
    # Leave out the empty choice - Django words it differently between versions
    labels = [label for value, label in form.fields["parent"].choices if value != ""]
    assert labels == ["A", "\u2003B", "\u2003\u2003C", "X"]


def test_search_form__still_validates_pks(tree):
    a, b, c, x = tree
    form = forms.SearchForm(
        {"q": "x", "active_wikis": [b.pk, c.pk]}, available_wikis=Wiki.objects.all()
    )
    assert form.is_valid()
    assert set(form.cleaned_data["active_wikis"]) == {b, c}


# Wiki forms


def form_data(**overrides):
    data = {
        "title": "New",
        "slug_part": "new",
        "description": "",
        "perm_read": constants.PERM_PUBLIC,
        "perm_edit": constants.PERM_SU,
        "markup_engine": "markdown",
    }
    data.update(overrides)
    return data


def test_form__nested_off__parent_hidden_and_disabled(tree):
    a, b, c, x = tree
    form = forms.WikiForm(instance=b, user=None)
    assert form.fields["parent"].disabled
    assert 'type="hidden"' in str(form["parent"])


def test_form__nested_off__cannot_set_parent(tree, superuser):
    a, *_ = tree
    form = forms.WikiCreateForm(form_data(parent=a.pk), user=superuser)
    assert form.is_valid()
    assert form.save(commit=False).parent is None


def test_form__nested_off__editing_child_keeps_parent_and_checks_siblings(tree):
    a, b, c, x = tree
    Wiki.objects.create(title="B2", slug_part="b2", parent=a)
    form = forms.WikiForm(form_data(slug_part="b2", title="B"), instance=b, user=None)
    assert not form.is_valid()
    assert "__all__" in form.errors or "slug" in form.errors


def test_form__nested_on__parent_choices_are_wikis_user_can_manage(
    tree, staff, settings
):
    settings.POWERWIKI_NESTED = True
    a, b, c, x = tree
    hidden = Wiki.objects.create(title="Hidden", slug_part="hidden")  # superuser only
    form = forms.WikiCreateForm(user=staff)
    assert set(form.fields["parent"].queryset) == {a, b, c, x}
    assert hidden not in form.fields["parent"].queryset


def test_form__nested_on__parent_choices_exclude_self_and_descendants(
    tree, superuser, settings
):
    settings.POWERWIKI_NESTED = True
    a, b, c, x = tree
    form = forms.WikiForm(instance=b, user=superuser)
    assert set(form.fields["parent"].queryset) == {a, x}


def test_form__nested_on__keeps_current_parent_user_cannot_manage(
    tree, staff, settings
):
    settings.POWERWIKI_NESTED = True
    a, b, c, x = tree
    a.perm_manage = constants.PERM_SU
    a.save()
    form = forms.WikiForm(instance=b, user=staff)
    assert a in form.fields["parent"].queryset


def test_form__nested_on__create_child(tree, staff, settings):
    settings.POWERWIKI_NESTED = True
    a, *_ = tree
    form = forms.WikiCreateForm(form_data(parent=a.pk), user=staff)
    assert form.is_valid(), form.errors
    wiki = form.save()
    assert wiki.slug == "a.new"


def test_form__nested_on__parent_not_manageable__invalid(tree, staff, settings):
    settings.POWERWIKI_NESTED = True
    a, *_ = tree
    a.perm_manage = constants.PERM_SU
    a.save()
    form = forms.WikiCreateForm(form_data(parent=a.pk), user=staff)
    assert not form.is_valid()
    assert "parent" in form.errors


def test_form__nested_on__duplicate_sibling__invalid(tree, staff, settings):
    settings.POWERWIKI_NESTED = True
    a, *_ = tree
    form = forms.WikiCreateForm(form_data(parent=a.pk, slug_part="b"), user=staff)
    assert not form.is_valid()


def test_form__nested_on__same_slug_under_other_parent__valid(tree, staff, settings):
    settings.POWERWIKI_NESTED = True
    a, b, c, x = tree
    form = forms.WikiCreateForm(form_data(parent=x.pk, slug_part="b"), user=staff)
    assert form.is_valid(), form.errors


def test_form__nested_on__duplicate_root_slug__invalid(tree, staff, settings):
    settings.POWERWIKI_NESTED = True
    form = forms.WikiCreateForm(form_data(slug_part="a"), user=staff)
    assert not form.is_valid()


def test_form__slug_with_dot__invalid(tree, staff, settings):
    settings.POWERWIKI_NESTED = True
    form = forms.WikiCreateForm(form_data(slug_part="a.b"), user=staff)
    assert not form.is_valid()
    assert "slug_part" in form.errors


# Create and settings views


def test_view__create_nested_wiki(client, tree, superuser, settings):
    settings.POWERWIKI_NESTED = True
    a, *_ = tree
    client.force_login(superuser)
    response = client.post(
        reverse("powerwiki:wiki-add"), form_data(parent=a.pk, slug_part="child")
    )
    wiki = Wiki.objects.get(slug="a.child")
    assert response.status_code == 302
    assert response["Location"] == "/wiki/a.child/"
    assert wiki.parent == a


def test_view__settings__rename_rewrites_nested_wikis(client, tree, superuser):
    a, b, c, x = tree
    client.force_login(superuser)
    response = client.post(
        reverse("powerwiki:wiki-settings", args=["a"]),
        {
            **form_data(title="A", slug_part="z", perm_manage=constants.PERM_STAFF),
            "user_permissions-TOTAL_FORMS": 0,
            "user_permissions-INITIAL_FORMS": 0,
            "user_permissions-MIN_NUM_FORMS": 0,
            "user_permissions-MAX_NUM_FORMS": 1000,
        },
    )
    assert response.status_code == 302
    assert set(Wiki.objects.values_list("slug", flat=True)) == {
        "z",
        "z.b",
        "z.b.c",
        "x",
    }


def test_view__settings__nested_wiki(client, tree, superuser):
    client.force_login(superuser)
    assert (
        client.get(reverse("powerwiki:wiki-settings", args=["a.b"])).status_code == 200
    )


def test_view__user_permission_is_per_wiki_for_now(client, tree):
    """Core nesting doesn't change access: a row on a parent isn't inherited"""
    a, b, c, x = tree
    b.perm_read = constants.PERM_SU
    b.save()
    user = baker.make(User)
    baker.make(WikiUserPermission, wiki=a, user=user)
    client.force_login(user)
    assert client.get("/wiki/a.b/").status_code in (403, 404)
