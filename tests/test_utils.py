from datetime import date

import pytest
from django.test import RequestFactory

from septicdue.core.utils import add_months, days_phrase, join_words, normalize_phone, safe_next
from septicdue.version import BuildInfo, get_build_info


@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2026, 1, 15), 1, date(2026, 2, 15)),
        (date(2026, 1, 31), 1, date(2026, 2, 28)),
        (date(2028, 1, 31), 1, date(2028, 2, 29)),
        (date(2026, 11, 30), 3, date(2027, 2, 28)),
        (date(2026, 6, 1), 36, date(2029, 6, 1)),
        (date(2026, 3, 31), -1, date(2026, 2, 28)),
    ],
)
def test_add_months(start, months, expected):
    assert add_months(start, months) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("508-555-0199", "+15085550199"),
        ("(508) 555 0199", "+15085550199"),
        ("1 508 555 0199", "+15085550199"),
        ("+44 20 7946 0958", "+442079460958"),
        ("555-0199", None),
        ("", None),
        (None, None),
        ("+12", None),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


def test_days_phrase():
    assert days_phrase(0) == "today"
    assert days_phrase(1) == "tomorrow"
    assert days_phrase(-1) == "yesterday"
    assert days_phrase(5) == "in 5 days"
    assert days_phrase(-12) == "12 days ago"


def test_join_words():
    assert join_words([]) == ""
    assert join_words(["a pump-out"]) == "a pump-out"
    assert join_words(["a", "b"]) == "a and b"
    assert join_words(["a", "", "b", "c"]) == "a, b and c"


def test_safe_next_rejects_other_hosts():
    rf = RequestFactory()
    assert safe_next(rf.post("/", {"next": "/queue/"}), "/x/") == "/queue/"
    assert safe_next(rf.post("/", {"next": "https://evil.example/"}), "/x/") == "/x/"
    assert safe_next(rf.get("/"), "/x/") == "/x/"


def test_build_info_labels(monkeypatch):
    info = BuildInfo("1.2.3", "42", "abcdef1234567", "2026-12-17")
    assert info.short_sha == "abcdef1"
    assert info.label == "v1.2.3 · build 42 · abcdef1"
    assert info.full_version == "1.2.3+42.abcdef1"
    assert info.as_dict()["full_version"] == "1.2.3+42.abcdef1"
    dev = BuildInfo("1.2.3", "dev", "", "")
    assert dev.label == "v1.2.3"
    assert dev.full_version == "1.2.3"

    monkeypatch.setenv("SEPTICDUE_BUILD_NUMBER", "7")
    monkeypatch.setenv("SEPTICDUE_GIT_SHA", "1234567890")
    assert get_build_info().full_version.endswith("+7.1234567")
