from django_powerwiki.markup.rest import RestructuredText


def render(raw):
    return RestructuredText(wiki=None, page=None).to_html(raw, user=None)


def test_to_html__paragraph():
    assert render("Hello *world*") == "<p>Hello <em>world</em></p>\n"


def test_to_html__wiki_role():
    html = render(":wiki:`Some Page`")
    assert 'href="some-page"' in html


def test_to_html__wiki_role__sub_page():
    html = render(":wiki:`Guides/Setup Steps`")
    assert 'href="guides/setup-steps"' in html


def test_to_html__asset_role():
    html = render(":asset:`Some Image`")
    assert 'href="asset:some-image"' in html


def make_fail(monkeypatch, message="boom"):
    def fail(*args, **kwargs):
        raise ValueError(message)

    monkeypatch.setattr("django_powerwiki.markup.rest.publish_parts", fail)


def test_to_html__render_error__returns_error_message(monkeypatch):
    make_fail(monkeypatch)
    html = render("anything")
    assert "powerwiki-render-error" in html
    assert "RST render error: boom" in html


def test_to_html__render_error__message_is_escaped(monkeypatch):
    make_fail(monkeypatch, "<b>bad</b>")
    html = render("anything")
    assert "<b>" not in html
    assert "&lt;b&gt;" in html


def test_to_html__render_error__roles_restored(monkeypatch):
    from docutils.parsers.rst.roles import _roles

    before = dict(_roles)
    make_fail(monkeypatch)
    render("anything")
    assert _roles == before


def test_to_html__include__does_not_read_files(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET")
    html = render(f".. include:: {secret}")
    assert "TOP SECRET" not in html


def test_to_html__include_literal__does_not_read_files(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET")
    html = render(
        f".. literalinclude:: {secret}\n\n.. include:: {secret}\n   :literal:"
    )
    assert "TOP SECRET" not in html


def test_to_html__raw__not_rendered():
    html = render(".. raw:: html\n\n   <b>raw</b>\n")
    assert "<b>raw</b>" not in html


def test_to_html__does_not_read_docutils_config(tmp_path, monkeypatch):
    (tmp_path / "docutils.conf").write_text("[general]\nfile_insertion_enabled: yes\n")
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET")
    monkeypatch.chdir(tmp_path)
    assert "TOP SECRET" not in render(f".. include:: {secret}")
