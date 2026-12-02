import pytest

from worker.pipeline.reliability import ReliabilityCheckFailed, check_reliability


def test_accepts_a_matching_video():
    check_reliability(
        video_title="Édith Piaf - La Vie en rose (Audio officiel)",
        duration_seconds=180.0,
        requested_artist="Édith Piaf",
        requested_title="La Vie en rose",
    )


def test_comparison_is_accent_and_case_insensitive():
    check_reliability(
        video_title="EDITH PIAF - la vie EN ROSE",
        duration_seconds=180.0,
        requested_artist="Édith Piaf",
        requested_title="La Vie en rose",
    )


def test_rejects_when_artist_is_missing_from_the_video_title():
    with pytest.raises(ReliabilityCheckFailed):
        check_reliability(
            video_title="Un clip sans rapport",
            duration_seconds=180.0,
            requested_artist="Édith Piaf",
            requested_title="La Vie en rose",
        )


def test_rejects_when_title_is_missing_from_the_video_title():
    with pytest.raises(ReliabilityCheckFailed):
        check_reliability(
            video_title="Édith Piaf - Non, je ne regrette rien",
            duration_seconds=180.0,
            requested_artist="Édith Piaf",
            requested_title="La Vie en rose",
        )


@pytest.mark.parametrize("duration", [119.0, 481.0, 10.0, 3600.0])
def test_rejects_duration_outside_two_to_eight_minutes(duration):
    with pytest.raises(ReliabilityCheckFailed):
        check_reliability(
            video_title="Édith Piaf - La Vie en rose",
            duration_seconds=duration,
            requested_artist="Édith Piaf",
            requested_title="La Vie en rose",
        )


@pytest.mark.parametrize("duration", [120.0, 480.0, 200.0])
def test_accepts_duration_within_bounds(duration):
    check_reliability(
        video_title="Édith Piaf - La Vie en rose",
        duration_seconds=duration,
        requested_artist="Édith Piaf",
        requested_title="La Vie en rose",
    )


@pytest.mark.parametrize("keyword", ["live", "remix", "cover", "reprise"])
def test_rejects_an_unrequested_version_keyword(keyword):
    with pytest.raises(ReliabilityCheckFailed):
        check_reliability(
            video_title=f"Édith Piaf - La Vie en rose ({keyword})",
            duration_seconds=180.0,
            requested_artist="Édith Piaf",
            requested_title="La Vie en rose",
        )


@pytest.mark.parametrize("keyword", ["live", "remix", "cover", "reprise"])
def test_accepts_a_version_keyword_requested_explicitly_in_the_title(keyword):
    check_reliability(
        video_title=f"Édith Piaf - La Vie en rose ({keyword})",
        duration_seconds=180.0,
        requested_artist="Édith Piaf",
        requested_title=f"La Vie en rose {keyword}",
    )


def test_accepts_a_version_keyword_requested_explicitly_in_the_artist():
    check_reliability(
        video_title="Édith Piaf Live - La Vie en rose",
        duration_seconds=180.0,
        requested_artist="Édith Piaf Live",
        requested_title="La Vie en rose",
    )
