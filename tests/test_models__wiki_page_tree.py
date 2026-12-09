"""
Wiki.page_tree
"""

from model_bakery import baker

from django_powerwiki.models import Page, Wiki


def make_pages(wiki, *paths):
    return [
        baker.make(Page, wiki=wiki, path=path, title=path.title()) for path in paths
    ]


def test_page_tree__no_pages__empty(wiki):
    assert wiki.page_tree() == []


def test_page_tree__flat_pages__sorted_roots(wiki):
    make_pages(wiki, "b", "a")
    tree = wiki.page_tree()
    assert [node["title"] for node in tree] == ["A", "B"]
    assert all(node["children"] == [] for node in tree)


def test_page_tree__existing_page__has_title_and_url(wiki):
    baker.make(Page, wiki=wiki, path="one", title="First Page")
    (node,) = wiki.page_tree()
    assert node == {
        "title": "First Page",
        "url": "/wiki/slug/one/",
        "exists": True,
        "children": [],
    }


def test_page_tree__nested_pages__children_under_parent(wiki):
    make_pages(wiki, "a", "a/b", "a/b/c", "a/d")
    (root,) = wiki.page_tree()
    assert root["title"] == "A"
    assert [child["title"] for child in root["children"]] == ["A/B", "A/D"]
    (grandchild,) = root["children"][0]["children"]
    assert grandchild["title"] == "A/B/C"


def test_page_tree__missing_parents__included_as_empty_nodes(wiki):
    make_pages(wiki, "section/deep/page")
    (section,) = wiki.page_tree()
    assert section == {
        "title": "Section",
        "url": "/wiki/slug/section/",
        "exists": False,
        "children": [
            {
                "title": "Deep",
                "url": "/wiki/slug/section/deep/",
                "exists": False,
                "children": [
                    {
                        "title": "Section/Deep/Page",
                        "url": "/wiki/slug/section/deep/page/",
                        "exists": True,
                        "children": [],
                    }
                ],
            }
        ],
    }


def test_page_tree__existing_parent__not_marked_missing(wiki):
    make_pages(wiki, "a", "a/b")
    (root,) = wiki.page_tree()
    assert root["exists"] is True
    assert root["children"][0]["exists"] is True


def test_page_tree__other_wikis_pages__excluded(wiki):
    other = baker.make(Wiki, slug_part="other")
    make_pages(wiki, "mine")
    make_pages(other, "theirs")
    assert [node["title"] for node in wiki.page_tree()] == ["Mine"]


def test_page_tree__many_pages__constant_queries(wiki, django_assert_num_queries):
    make_pages(wiki, *[f"section/page-{i}" for i in range(20)])
    with django_assert_num_queries(1):
        wiki.page_tree()
