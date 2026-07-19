"""Deterministic review tools: guide parsing, banned terms, tone metrics, claims.

Every tool has a JSON schema for the API and a pure-Python handler that runs
without a network or an API key. The agent binds the draft and guide text
server-side, so the model calls tools by name without echoing the documents.
"""

from __future__ import annotations

import re
from typing import Any

DEFAULT_JARGON: list[str] = [
    "synergy",
    "leverage",
    "best-in-class",
    "cutting-edge",
    "seamless",
    "robust",
    "scalable",
    "holistic",
    "paradigm",
    "disrupt",
    "turnkey",
    "utilize",
    "mission-critical",
    "next-generation",
    "game-changing",
]

_SECTION_ALIASES: list[tuple[str, str]] = [
    ("voice", "voice_adjectives"),
    ("banned", "banned_terms"),
    ("avoid", "banned_terms"),
    ("preferred", "preferred_terms"),
    ("reading", "reading_level_target"),
]

_CLAIM_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bbest\b", re.IGNORECASE), "superlative 'best' needs substantiation"),
    (re.compile(r"#\s?1\b|\bnumber\s+one\b", re.IGNORECASE), "'#1' ranking claim needs a source"),
    (re.compile(r"\bguaranteed?\b", re.IGNORECASE), "'guaranteed' is an absolute claim"),
    (re.compile(r"\bproven\b", re.IGNORECASE), "'proven' requires evidence"),
    (re.compile(r"\bworld[- ]class\b", re.IGNORECASE), "superlative 'world-class' needs substantiation"),
    (re.compile(r"\bindustry[- ]leading\b", re.IGNORECASE), "'industry-leading' claim needs a source"),
]

_PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?\s?%")
_CITATION_RE = re.compile(
    r"according to|source|study|survey|\[\d+\]|\(20\d\d\)", re.IGNORECASE
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_PASSIVE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?\w+(?:ed|en)\b", re.IGNORECASE
)
_WORD_RE = re.compile(r"[A-Za-z0-9'-]+")


def _section_key(heading: str) -> str | None:
    lowered = heading.lower()
    for needle, key in _SECTION_ALIASES:
        if needle in lowered:
            return key
    return None


def _split_items(value: str) -> list[str]:
    parts = re.split(r"[,;]", value)
    return [p.strip() for p in parts if p.strip()]


def _parse_preferred(item: str) -> tuple[str, str] | None:
    for sep in ("->", "=>", ":"):
        if sep in item:
            left, right = item.split(sep, 1)
            if left.strip() and right.strip():
                return left.strip(), right.strip()
    return None


def parse_guide(text: str) -> dict[str, Any]:
    """Parse a markdown or YAML-ish brand guide into structured sections.

    Recognized sections: voice adjectives, banned terms, preferred terms
    (entries like "utilize -> use"), and reading level target.
    """
    guide: dict[str, Any] = {
        "voice_adjectives": [],
        "banned_terms": [],
        "preferred_terms": {},
        "reading_level_target": None,
    }
    current: str | None = None

    def add(key: str, raw: str) -> None:
        if key == "reading_level_target":
            match = re.search(r"\d+", raw)
            if match:
                guide[key] = int(match.group())
            return
        for item in _split_items(raw):
            if key == "preferred_terms":
                pair = _parse_preferred(item)
                if pair:
                    guide[key][pair[0].lower()] = pair[1]
            elif item.lower() not in (v.lower() for v in guide[key]):
                guide[key].append(item)

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        heading = re.match(r"^#+\s*(.+)$", stripped)
        if heading:
            current = _section_key(heading.group(1))
            continue
        keyval = re.match(r"^([A-Za-z][A-Za-z ]{2,40}):\s*(.*)$", stripped)
        if keyval and _section_key(keyval.group(1)):
            current = _section_key(keyval.group(1))
            if keyval.group(2):
                add(current, keyval.group(2))
            continue
        bullet = re.match(r"^[-*+]\s+(.+)$", stripped)
        if bullet and current:
            add(current, bullet.group(1))
        elif current and not bullet:
            add(current, stripped)
    return guide


def banned_terms_check(
    text: str,
    banned_terms: list[str],
    preferred_terms: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Find banned terms in the draft with 1-indexed line numbers."""
    preferred_terms = {k.lower(): v for k, v in (preferred_terms or {}).items()}
    hits: list[dict[str, Any]] = []
    patterns = [
        (term, re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE))
        for term in banned_terms
        if term.strip()
    ]
    for line_no, line in enumerate(text.splitlines(), start=1):
        for term, pattern in patterns:
            if pattern.search(line):
                replacement = preferred_terms.get(term.lower())
                hits.append(
                    {
                        "line": line_no,
                        "term": term,
                        "excerpt": line.strip()[:160],
                        "suggestion": f"Replace '{term}' with '{replacement}'." if replacement else "",
                    }
                )
    return hits


def tone_metrics(text: str, jargon_terms: list[str] | None = None) -> dict[str, Any]:
    """Compute avg sentence length, passive voice ratio, and jargon density."""
    jargon = jargon_terms if jargon_terms is not None else DEFAULT_JARGON
    normalized = " ".join(text.split())
    sentences = [s for s in _SENTENCE_SPLIT_RE.split(normalized) if _WORD_RE.search(s)]
    words = _WORD_RE.findall(normalized)
    word_count = len(words)
    sentence_count = len(sentences)
    passive_count = sum(1 for s in sentences if _PASSIVE_RE.search(s))
    hits: list[str] = []
    for term in jargon:
        pattern = re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)
        hits.extend(m.group().lower() for m in pattern.finditer(normalized))
    return {
        "sentence_count": sentence_count,
        "word_count": word_count,
        "avg_sentence_length": round(word_count / sentence_count, 1) if sentence_count else 0.0,
        "passive_voice_ratio": round(passive_count / sentence_count, 2) if sentence_count else 0.0,
        "jargon_density": round(len(hits) / word_count, 3) if word_count else 0.0,
        "jargon_hits": hits,
    }


def claims_flag(text: str) -> list[dict[str, Any]]:
    """Flag superlatives and unsubstantiated claims with 1-indexed line numbers.

    Flags: best, #1, guaranteed, proven, world-class, industry-leading, and
    percentage figures with no citation marker on the same line.
    """
    flags: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for pattern, reason in _CLAIM_PATTERNS:
            match = pattern.search(line)
            if match:
                flags.append(
                    {
                        "line": line_no,
                        "match": match.group(),
                        "reason": reason,
                        "excerpt": line.strip()[:160],
                    }
                )
        percent = _PERCENT_RE.search(line)
        if percent and not _CITATION_RE.search(line):
            flags.append(
                {
                    "line": line_no,
                    "match": percent.group(),
                    "reason": "percentage claim with no citation nearby",
                    "excerpt": line.strip()[:160],
                }
            )
    return flags


PARSE_GUIDE_TOOL: dict[str, Any] = {
    "name": "parse_guide",
    "description": (
        "Parse the brand guide supplied with this review into structured sections: "
        "voice adjectives, banned terms, preferred replacements, reading level target."
    ),
    "input_schema": {"type": "object", "properties": {}},
}

BANNED_TERMS_TOOL: dict[str, Any] = {
    "name": "banned_terms_check",
    "description": (
        "Scan the draft for the guide's banned terms. Returns each hit with a "
        "1-indexed line number, an excerpt, and the preferred replacement if any."
    ),
    "input_schema": {"type": "object", "properties": {}},
}

TONE_METRICS_TOOL: dict[str, Any] = {
    "name": "tone_metrics",
    "description": (
        "Compute tone metrics for the draft: average sentence length, passive "
        "voice ratio, and jargon density with the matched jargon terms."
    ),
    "input_schema": {"type": "object", "properties": {}},
}

CLAIMS_FLAG_TOOL: dict[str, Any] = {
    "name": "claims_flag",
    "description": (
        "Flag superlatives and unsubstantiated claims in the draft (best, #1, "
        "guaranteed, proven, uncited percentages) with line numbers."
    ),
    "input_schema": {"type": "object", "properties": {}},
}

TOOLS: list[dict[str, Any]] = [
    PARSE_GUIDE_TOOL,
    BANNED_TERMS_TOOL,
    TONE_METRICS_TOOL,
    CLAIMS_FLAG_TOOL,
]

__all__ = [
    "DEFAULT_JARGON",
    "TOOLS",
    "PARSE_GUIDE_TOOL",
    "BANNED_TERMS_TOOL",
    "TONE_METRICS_TOOL",
    "CLAIMS_FLAG_TOOL",
    "parse_guide",
    "banned_terms_check",
    "tone_metrics",
    "claims_flag",
]
