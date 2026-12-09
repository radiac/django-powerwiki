"""
Nested wikis: the model
"""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test.utils import override_settings
from model_bakery import baker

from django_powerwiki import constants
from django_powerwiki.models import Asset, Page, Wiki


@pytest.fixture
def tree(db):
    """a > a.b > a.b.c, and a separate root x"""
    a = Wiki.objects.create(title="A", slug_part="a")
    b = Wiki.objects.create(title="B", slug_part="b", parent=a)
    c = Wiki.objects.create(title="C", slug_part="c", parent=b)
    x = Wiki.objects.create(title="X", slug_part="x")
    return a, b, c, x


def test_slug__root__is_slug(db):
    assert Wiki.objects.create(title="A", slug_part="a").slug == "a"


def test_slug__nested__joins_parents(tree):
    a, b, c, x = tree
    assert (a.slug, b.slug, c.slug) == ("a", "a.b", "a.b.c")


def test_slug__lowercase(db):
    assert Wiki.objects.create(title="A", slug_part="AbC").slug == "abc"


def test_slug__rejects_dot(db):
    wiki = Wiki(title="A", slug_part="a.b")
    with pytest.raises(ValidationError) as e:
        wiki.full_clean()
    assert "slug_part" in e.value.message_dict


def test_slug__root_duplicate__rejected(tree):
    with pytest.raises(IntegrityError), transaction.atomic():
        Wiki.objects.create(title="A2", slug_part="a")


def test_slug__sibling_duplicate__rejected(tree):
    a, *_ = tree
    with pytest.raises(IntegrityError), transaction.atomic():
        Wiki.objects.create(title="B2", slug_part="b", parent=a)


def test_slug__same_under_different_parents__allowed(tree):
    a, b, c, x = tree
    child = Wiki.objects.create(title="B", slug_part="b", parent=x)
    assert child.slug == "x.b"


def test_slug__duplicate__fails_validation(tree):
    a, *_ = tree
    wiki = Wiki(title="B2", slug_part="b", parent=a)
    with override_settings(POWERWIKI_NESTED=True), pytest.raises(ValidationError):
        wiki.full_clean()


def test_rename__rewrites_descendants(tree):
    a, b, c, x = tree
    a.slug_part = "z"
    a.save()
    assert list(Wiki.objects.order_by("slug").values_list("slug", flat=True)) == [
        "x",
        "z",
        "z.b",
        "z.b.c",
    ]


def test_rename__does_not_touch_lookalikes(tree):
    """a's rename must not rewrite 'ab' or 'a-b', which merely start with 'a'"""
    a, *_ = tree
    ab = Wiki.objects.create(title="AB", slug_part="ab")
    dash = Wiki.objects.create(title="A-B", slug_part="a-b")
    a.slug_part = "z"
    a.save()
    ab.refresh_from_db()
    dash.refresh_from_db()
    assert (ab.slug, dash.slug) == ("ab", "a-b")


def test_move__rewrites_descendants(tree):
    a, b, c, x = tree
    with override_settings(POWERWIKI_NESTED=True):
        b.parent = x
        b.full_clean()
    b.save()
    c.refresh_from_db()
    assert (b.slug, c.slug) == ("x.b", "x.b.c")


def test_move__to_root(tree):
    a, b, c, x = tree
    b.parent = None
    b.save()
    c.refresh_from_db()
    assert (b.slug, c.slug) == ("b", "b.c")


def test_move__under_self__rejected(tree):
    a, *_ = tree
    a.parent = a
    with pytest.raises(ValidationError):
        a.save()


def test_move__under_descendant__rejected(tree):
    a, b, c, x = tree
    a.parent = c
    with pytest.raises(ValidationError):
        a.save()
    with pytest.raises(ValidationError):
        a.clean()


def test_save__update_fields_slug__also_saves_slug(tree):
    a, *_ = tree
    a.slug_part = "z"
    a.save(update_fields=["slug_part"])
    assert Wiki.objects.get(pk=a.pk).slug == "z"


def test_delete__with_children__protected(tree):
    from django.db.models import ProtectedError

    a, *_ = tree
    with pytest.raises(ProtectedError):
        a.delete()


# POWERWIKI_NESTED


def test_nested_off__new_child__rejected(db):
    a = Wiki.objects.create(title="A", slug_part="a")
    child = Wiki(title="B", slug_part="b", parent=a)
    with pytest.raises(ValidationError) as e:
        child.full_clean()
    assert "parent" in e.value.message_dict


def test_nested_on__new_child__allowed(db, settings):
    settings.POWERWIKI_NESTED = True
    a = Wiki.objects.create(title="A", slug_part="a")
    Wiki(title="B", slug_part="b", parent=a).full_clean()


def test_nested_off__existing_child__stays_valid(tree):
    """Turning nesting off doesn't break wikis which are already nested"""
    a, b, c, x = tree
    b.refresh_from_db()
    b.title = "Renamed"
    b.full_clean()
    b.save()
    assert b.slug == "a.b"


def test_nested_off__existing_child__can_be_renamed(tree):
    a, b, c, x = tree
    b.slug_part = "bb"
    b.full_clean()
    b.save()
    c.refresh_from_db()
    assert c.slug == "a.bb.c"


def test_nested_off__existing_child__cannot_be_moved(tree):
    a, b, c, x = tree
    b.parent = x
    with pytest.raises(ValidationError):
        b.full_clean()


# Helpers


def test_depth(tree):
    a, b, c, x = tree
    assert (a.depth, b.depth, c.depth) == (0, 1, 2)


def test_descendants(tree):
    a, b, c, x = tree
    assert set(a.descendants()) == {b, c}
    assert set(b.descendants()) == {c}
    assert set(c.descendants()) == set()


def test_descendants__ignores_lookalikes(tree):
    a, *_ = tree
    Wiki.objects.create(title="AB", slug_part="ab")
    Wiki.objects.create(title="A-B", slug_part="a-b")
    assert {w.slug for w in a.descendants()} == {"a.b", "a.b.c"}


def test_ancestors(tree):
    a, b, c, x = tree
    assert set(c.ancestors()) == {a, b}
    assert set(a.ancestors()) == set()


def test_in_trees(tree):
    a, b, c, x = tree
    assert set(Wiki.objects.in_trees(["a.b"])) == {b, c}
    assert set(Wiki.objects.in_trees(["a", "x"])) == {a, b, c, x}
    assert set(Wiki.objects.in_trees([])) == set()


def test_in_trees__any_case(tree):
    a, b, c, x = tree
    assert set(Wiki.objects.in_trees(["A.B"])) == {b, c}


# Manage queryset


def test_can_manage__levels(db, django_user_model):
    su = Wiki.objects.create(title="su", slug_part="su", perm_manage=constants.PERM_SU)
    staff = Wiki.objects.create(
        title="staff", slug_part="staff", perm_manage=constants.PERM_STAFF
    )
    user = baker.make(django_user_model)
    staff_user = baker.make(django_user_model, is_staff=True)
    superuser = baker.make(django_user_model, is_superuser=True)
    assert set(Wiki.objects.can_manage(superuser)) == {su, staff}
    assert set(Wiki.objects.can_manage(staff_user)) == {staff}
    assert set(Wiki.objects.can_manage(user)) == set()


def test_can_manage__per_user_permission(db, django_user_model):
    from django_powerwiki.models import WikiUserPermission

    wiki = Wiki.objects.create(title="w", slug_part="w", perm_manage=constants.PERM_SU)
    other = Wiki.objects.create(title="o", slug_part="o", perm_manage=constants.PERM_SU)
    user = baker.make(django_user_model)
    baker.make(WikiUserPermission, user=user, wiki=wiki, can_manage=True)
    baker.make(WikiUserPermission, user=user, wiki=other, can_manage=False)
    assert set(Wiki.objects.can_manage(user)) == {wiki}


# Things which hang off the slug


def test_page__urls_use_slug(tree):
    a, b, c, x = tree
    page = Page.objects.create(wiki=c, path="p", title="P")
    assert page.get_absolute_url() == "/wiki/a.b.c/p/"
    assert page.get_edit_url() == "/wiki/a.b.c/p/_edit/"
    assert c.get_absolute_url() == "/wiki/a.b.c/"


def test_asset__upload_path_uses_slug(tree):
    """a.x and b.x must not share a folder"""
    a, b, c, x = tree
    other = Wiki.objects.create(title="other", slug_part="b", parent=x)
    one = baker.make(Asset, wiki=b, name="one", _create_files=True)
    two = baker.make(Asset, wiki=other, name="two", _create_files=True)
    assert "powerwiki/a.b/" in one.file.name
    assert "powerwiki/x.b/" in two.file.name


def test_page__link_to_nested_wiki(tree):
    a, b, c, x = tree
    target = Page.objects.create(wiki=c, path="target", title="Target")
    source = Page.objects.create(
        wiki=x, path="source", title="Source", content="[[wiki:a.b.c:target]]"
    )
    assert list(source.links.all()) == [target]
    assert source.refs == ["a.b.c:target"]


# Setting slug on a root wiki, as before nesting existed


def test_slug_part_kwarg__baker__without_parent(db):
    wiki = baker.make(Wiki, slug_part="named")
    assert (wiki.slug_part, wiki.slug) == ("named", "named")


def test_slug_part__nested__slug_is_built_not_set(db):
    a = Wiki.objects.create(title="A", slug_part="a")
    child = Wiki.objects.create(title="B", slug_part="b", parent=a)
    assert child.slug == "a.b"


def test_slug__assigned__overwritten_on_save(tree):
    """Never set slug directly: it's built from slug_part and the parent"""
    a, b, *_ = tree
    a.slug = "z"
    b.slug = "z"
    a.save()
    b.save()
    assert Wiki.objects.get(pk=a.pk).slug == "a"
    assert Wiki.objects.get(pk=b.pk).slug == "a.b"


def test_slug__passed_to_constructor__overwritten_on_save(db):
    wiki = Wiki.objects.create(title="A", slug="a", slug_part="b")
    assert wiki.slug == "b"
