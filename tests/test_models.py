"""Tests for review models."""

import pytest
from pydantic import ValidationError

from brandvoice_agent.models import BrandGuide, Finding, ReviewResult, ToneMetrics


def test_brand_guide_defaults():
    guide = BrandGuide()
    assert guide.voice_adjectives == []
    assert guide.banned_terms == []
    assert guide.preferred_terms == {}
    assert guide.reading_level_target is None


def test_finding_rejects_invalid_severity():
    with pytest.raises(ValidationError):
        Finding(severity="critical", category="claim", issue="x")


def test_ranked_findings_orders_by_severity_then_line():
    result = ReviewResult(
        summary="ok",
        findings=[
            Finding(severity="low", category="tone", issue="c", line=1),
            Finding(severity="high", category="claim", issue="a", line=9),
            Finding(severity="medium", category="voice", issue="b"),
            Finding(severity="high", category="banned-term", issue="d", line=2),
        ],
    )
    ranked = result.ranked_findings()
    assert [(f.severity, f.line) for f in ranked] == [
        ("high", 2),
        ("high", 9),
        ("medium", None),
        ("low", 1),
    ]


def test_review_result_parses_from_dict():
    result = ReviewResult.model_validate(
        {
            "summary": "Mostly on voice.",
            "findings": [
                {
                    "severity": "high",
                    "category": "banned-term",
                    "issue": "Uses 'synergy'.",
                    "line": 3,
                    "excerpt": "true synergy",
                    "suggestion": "Before: true synergy. After: real teamwork.",
                }
            ],
            "metrics": {
                "sentence_count": 10,
                "word_count": 120,
                "avg_sentence_length": 12.0,
                "passive_voice_ratio": 0.1,
                "jargon_density": 0.02,
            },
        }
    )
    assert result.findings[0].line == 3
    assert isinstance(result.metrics, ToneMetrics)
    assert result.metrics.word_count == 120
