"""Tests for the deterministic review tools."""

from brandvoice_agent.tools import (
    TOOLS,
    banned_terms_check,
    claims_flag,
    parse_guide,
    tone_metrics,
)

MARKDOWN_GUIDE = """\
# Acme Brand Guide

## Voice adjectives
- plain
- direct
- confident

## Banned terms
- synergy
- game-changer
- utilize

## Preferred terms
- utilize -> use
- purchase -> buy

## Reading level
Target grade 8.
"""

YAMLISH_GUIDE = """\
voice: plain, direct
banned terms: synergy, leverage
preferred terms: utilize -> use; leverage -> use
reading level: 9
"""


def test_tool_schemas_are_registered():
    assert [t["name"] for t in TOOLS] == [
        "parse_guide",
        "banned_terms_check",
        "tone_metrics",
        "claims_flag",
    ]
    for tool in TOOLS:
        assert tool["description"]
        assert tool["input_schema"]["type"] == "object"


def test_parse_guide_markdown():
    guide = parse_guide(MARKDOWN_GUIDE)
    assert guide["voice_adjectives"] == ["plain", "direct", "confident"]
    assert guide["banned_terms"] == ["synergy", "game-changer", "utilize"]
    assert guide["preferred_terms"] == {"utilize": "use", "purchase": "buy"}
    assert guide["reading_level_target"] == 8


def test_parse_guide_yamlish():
    guide = parse_guide(YAMLISH_GUIDE)
    assert guide["voice_adjectives"] == ["plain", "direct"]
    assert guide["banned_terms"] == ["synergy", "leverage"]
    assert guide["preferred_terms"] == {"utilize": "use", "leverage": "use"}
    assert guide["reading_level_target"] == 9


def test_parse_guide_empty_text():
    guide = parse_guide("no recognizable sections here")
    assert guide["banned_terms"] == []
    assert guide["reading_level_target"] is None


def test_banned_terms_check_reports_line_numbers():
    text = "We create synergy.\nA fine line.\nPlease utilize our Synergy engine."
    hits = banned_terms_check(text, ["synergy", "utilize"], {"utilize": "use"})
    assert [(h["line"], h["term"]) for h in hits] == [
        (1, "synergy"),
        (3, "synergy"),
        (3, "utilize"),
    ]
    utilize_hit = next(h for h in hits if h["term"] == "utilize")
    assert "use" in utilize_hit["suggestion"]


def test_banned_terms_check_word_boundaries():
    hits = banned_terms_check("The synergyzer tool.", ["synergy"])
    assert hits == []


def test_tone_metrics_counts():
    text = "The cat sat here. The report was written by the intern. We leverage synergy daily."
    metrics = tone_metrics(text)
    assert metrics["sentence_count"] == 3
    assert metrics["word_count"] == 15
    assert metrics["avg_sentence_length"] == 5.0
    assert metrics["passive_voice_ratio"] == 0.33
    assert sorted(metrics["jargon_hits"]) == ["leverage", "synergy"]
    assert metrics["jargon_density"] == round(2 / 15, 3)


def test_tone_metrics_empty_text():
    metrics = tone_metrics("")
    assert metrics["sentence_count"] == 0
    assert metrics["avg_sentence_length"] == 0.0
    assert metrics["passive_voice_ratio"] == 0.0


def test_claims_flag_superlatives():
    text = "We are the best.\nResults guaranteed.\nA proven method.\nWe are #1 in CRM."
    reasons = {(f["line"], f["match"].lower()) for f in claims_flag(text)}
    assert (1, "best") in reasons
    assert (2, "guaranteed") in reasons
    assert (3, "proven") in reasons
    assert (4, "#1") in reasons


def test_claims_flag_percent_without_citation():
    flagged = claims_flag("Teams save 40% of their time.")
    assert len(flagged) == 1
    assert flagged[0]["match"] == "40%"
    assert "citation" in flagged[0]["reason"]


def test_claims_flag_percent_with_citation_passes():
    assert claims_flag("Teams save 40% of their time, according to our 2025 survey.") == []


def test_claims_flag_clean_text():
    assert claims_flag("Our product schedules follow-ups for you.") == []
