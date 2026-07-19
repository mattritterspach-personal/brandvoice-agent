"""The brand voice review agent loop."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from .models import BrandGuide, Finding, ReviewResult, ToneMetrics
from .prompts import SYSTEM_PROMPT
from .tools import TOOLS, banned_terms_check, claims_flag, parse_guide, tone_metrics

DEFAULT_MODEL = "claude-sonnet-4-5"

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


class ReviewError(Exception):
    """Raised when a review cannot be completed."""


class BrandVoiceAgent:
    """Reviews a draft against a brand guide with a tool-using loop.

    The loop sends the guide and draft, dispatches tool_use blocks to the
    deterministic handlers in tools.py, appends tool_result blocks, and
    repeats until the model stops calling tools. The final text is parsed
    into a ReviewResult. Deterministic tool hits are kept as a fallback so
    the review never loses tool evidence.
    """

    def __init__(
        self,
        client: Any | None = None,
        model: str | None = None,
        max_iterations: int = 10,
    ) -> None:
        self._client = client
        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_iterations = max_iterations

    @property
    def client(self) -> Any:
        """Lazily construct the Anthropic client so tests can inject a fake."""
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic()
        return self._client

    def run(self, draft: str, guide_text: str) -> ReviewResult:
        """Review the draft against the guide and return a ReviewResult."""
        state = _ReviewState(draft=draft, guide_text=guide_text)
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": (
                    "Review this draft against the brand guide.\n\n"
                    f"<brand_guide>\n{guide_text}\n</brand_guide>\n\n"
                    f"<draft>\n{draft}\n</draft>"
                ),
            }
        ]
        final_text = ""
        for _ in range(self.max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )
            tool_results: list[dict[str, Any]] = []
            for block in response.content:
                if getattr(block, "type", None) == "tool_use":
                    result = state.dispatch(block.name)
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result),
                            "is_error": isinstance(result, dict) and "error" in result,
                        }
                    )
            if not tool_results:
                final_text = _response_text(response)
                break
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
        return self._build_result(final_text, state)

    def _build_result(self, final_text: str, state: "_ReviewState") -> ReviewResult:
        parsed = _extract_json(final_text)
        if parsed is not None:
            try:
                result = ReviewResult.model_validate(
                    {
                        "summary": str(parsed.get("summary", "")).strip() or "Review complete.",
                        "findings": parsed.get("findings", []),
                    }
                )
                result.metrics = state.metrics
                return result
            except ValueError:
                pass
        # Fallback: build the result from deterministic tool evidence.
        summary = final_text.strip() or "Review complete. Findings assembled from tool output."
        return ReviewResult(
            summary=summary, findings=state.deterministic_findings(), metrics=state.metrics
        )


class _ReviewState:
    """Server-side binding of the draft and guide for tool dispatch."""

    def __init__(self, draft: str, guide_text: str) -> None:
        self.draft = draft
        self.guide_text = guide_text
        self._guide: BrandGuide | None = None
        self.metrics: ToneMetrics | None = None
        self.banned_hits: list[dict[str, Any]] = []
        self.claim_hits: list[dict[str, Any]] = []

    @property
    def guide(self) -> BrandGuide:
        if self._guide is None:
            self._guide = BrandGuide.model_validate(parse_guide(self.guide_text))
        return self._guide

    def dispatch(self, name: str) -> dict[str, Any]:
        """Run one tool by name against the bound draft and guide."""
        if name == "parse_guide":
            return self.guide.model_dump()
        if name == "banned_terms_check":
            self.banned_hits = banned_terms_check(
                self.draft, self.guide.banned_terms, self.guide.preferred_terms
            )
            return {"hits": self.banned_hits}
        if name == "tone_metrics":
            data = tone_metrics(self.draft)
            self.metrics = ToneMetrics.model_validate(data)
            return data
        if name == "claims_flag":
            self.claim_hits = claims_flag(self.draft)
            return {"flags": self.claim_hits}
        return {"error": f"unknown tool '{name}'"}

    def deterministic_findings(self) -> list[Finding]:
        """Convert raw tool hits into findings for the fallback path."""
        findings = [
            Finding(
                severity="high",
                category="banned-term",
                issue=f"Banned term '{hit['term']}'.",
                line=hit["line"],
                excerpt=hit["excerpt"],
                suggestion=hit["suggestion"] or f"Remove '{hit['term']}'.",
            )
            for hit in self.banned_hits
        ] + [
            Finding(
                severity="high",
                category="claim",
                issue=hit["reason"],
                line=hit["line"],
                excerpt=hit["excerpt"],
                suggestion="Cite a source or remove the claim.",
            )
            for hit in self.claim_hits
        ]
        return ReviewResult(summary="", findings=findings).ranked_findings()


def _response_text(response: Any) -> str:
    """Concatenate the text blocks of a Messages API response."""
    return "\n".join(
        block.text for block in response.content if getattr(block, "type", None) == "text"
    )


def _extract_json(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from text, tolerating code fences."""
    if not text:
        return None
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    candidates = [cleaned]
    match = _JSON_RE.search(cleaned)
    if match:
        candidates.append(match.group())
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return None
