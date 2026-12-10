import pytest

from django_powerwiki.utils import slugify_path


@pytest.mark.parametrize(
    "value,expected",
    [
        ("Some Page", "some-page"),
        ("guides/Setup Steps", "guides/setup-steps"),
        ("a_b/c-d", "a_b/c-d"),
        ("/leading/and/trailing/", "leading/and/trailing"),
        ("a//b", "a/b"),
        ("a/!!!/b", "a/b"),
        ("Café", "cafe"),
        ("", ""),
    ],
)
def test_slugify_path(value, expected):
    assert slugify_path(value) == expected
