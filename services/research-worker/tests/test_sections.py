"""Administrative sections must be excluded, and substantive ones must not be.
The distinction is narrow and getting it wrong costs real claims."""

from __future__ import annotations

import pytest
from eurepraxis_research.sections import is_administrative, scientific


@pytest.mark.parametrize(
    "section",
    [
        "Competing interests",
        "Conflict of Interest",
        "Data Availability Statement",
        "Funding Statement",
        "Author contributions",
        "Acknowledgements",
        "Ethics statement",
        "Abbreviations",
        "Supplementary information",
    ],
)
def test_paperwork_is_excluded(section):
    assert is_administrative(section)


@pytest.mark.parametrize(
    "section",
    [
        # The near-miss that substring matching gets wrong: this is an argument
        # about ethics, not an approval statement.
        "Challenges, Ethics and Equity",
        "Discussion",
        "Results",
        "3.2 Attention",
        "Funding mechanisms for newborn screening",
        "Data",
    ],
)
def test_substantive_sections_are_kept(section):
    assert not is_administrative(section)


def test_grobid_section_numbering_is_ignored():
    assert is_administrative("7 Acknowledgements")
    assert is_administrative("4.1. Competing interests")


def test_an_absent_section_is_not_administrative():
    # Better to extract from an unlabelled passage than to silently drop it.
    assert not is_administrative(None)
    assert not is_administrative("")


def test_filtering_keeps_everything_else():
    passages = [
        {"section": "Results", "text": "a"},
        {"section": "Competing interests", "text": "b"},
        {"section": None, "text": "c"},
    ]

    kept = scientific(passages)

    assert [p["text"] for p in kept] == ["a", "c"]
