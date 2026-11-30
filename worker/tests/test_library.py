import pytest

from worker.pipeline.library import slugify


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Édith Piaf", "edith-piaf"),
        ("  Les  Rita Mitsouko ", "les-rita-mitsouko"),
        ("AC/DC", "ac-dc"),
        ("Ça ira (live)", "ca-ira-live"),
        ("!!!", "sans-nom"),
    ],
)
def test_slugify_gives_ascii_without_spaces(text, expected):
    assert slugify(text) == expected
