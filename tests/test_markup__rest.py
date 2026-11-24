from powerwiki.markup.rest import RestructuredText


def render(raw):
    return RestructuredText(wiki=None, page=None).to_html(raw, user=None)


def test_to_html__paragraph():
    assert render("Hello *world*") == "<p>Hello <em>world</em></p>\n"


def test_to_html__wiki_role():
    html = render(":wiki:`Some Page`")
    assert 'href="some-page"' in html


def test_to_html__asset_role():
    html = render(":asset:`Some Image`")
    assert 'href="asset:some-image"' in html


def test_to_html__render_error__returns_error_message():
    # An include of a missing file is a severe docutils error, which raises
    html = render(".. include:: /does/not/exist.rst")
    assert "powerwiki-render-error" in html
    assert "RST render error" in html


def test_to_html__render_error__message_is_escaped():
    html = render(".. include:: /does/not/<b>exist</b>.rst")
    assert "<b>" not in html


def test_to_html__render_error__roles_restored():
    from docutils.parsers.rst.roles import _roles

    before = dict(_roles)
    render(".. include:: /does/not/exist.rst")
    assert _roles == before
