"""Pydantic models for brand guides, findings, and review results."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["high", "medium", "low"]

_SEVERITY_RANK: dict[str, int] = {"high": 0, "medium": 1, "low": 2}


class BrandGuide(BaseModel):
    """A parsed brand guide."""

    voice_adjectives: list[str] = Field(default_factory=list)
    banned_terms: list[str] = Field(default_factory=list)
    preferred_terms: dict[str, str] = Field(default_factory=dict)
    reading_level_target: int | None = None


class Finding(BaseModel):
    """A single review finding with a suggested rewrite."""

    severity: Severity
    category: str
    issue: str
    line: int | None = None
    excerpt: str = ""
    suggestion: str = ""


class ToneMetrics(BaseModel):
    """Deterministic tone measurements for a draft."""

    sentence_count: int
    word_count: int
    avg_sentence_length: float
    passive_voice_ratio: float
    jargon_density: float
    jargon_hits: list[str] = Field(default_factory=list)


class ReviewResult(BaseModel):
    """The final output of a brand voice review."""

    summary: str
    findings: list[Finding] = Field(default_factory=list)
    metrics: ToneMetrics | None = None

    def ranked_findings(self) -> list[Finding]:
        """Return findings sorted by severity (high first), then line number."""
        return sorted(
            self.findings,
            key=lambda f: (_SEVERITY_RANK.get(f.severity, 3), f.line if f.line is not None else 10**6),
        )
