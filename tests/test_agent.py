"""Agent loop tests with a fake Anthropic client returning scripted responses."""

import json
from types import SimpleNamespace

from brandvoice_agent.agent import BrandVoiceAgent, _extract_json


def tool_use(block_id, name, args=None):
    return SimpleNamespace(type="tool_use", id=block_id, name=name, input=args or {})


def text(value):
    return SimpleNamespace(type="text", text=value)


def response(blocks, stop_reason="end_turn"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason)


class FakeMessages:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        # Snapshot the messages list: the agent appends to it between calls.
        kwargs = {**kwargs, "messages": list(kwargs.get("messages", []))}
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError("fake client ran out of scripted responses")
        return self._responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.messages = FakeMessages(responses)


GUIDE = """\
## Banned terms
- synergy

## Preferred terms
- synergy -> teamwork
"""

DRAFT = "Our synergy is guaranteed.\nWe help teams plan their week."

FINAL_JSON = json.dumps(
    {
        "summary": "The draft breaks the guide twice on line 1.",
        "findings": [
            {
                "severity": "high",
                "category": "banned-term",
                "issue": "Uses banned term 'synergy'.",
                "line": 1,
                "excerpt": "Our synergy is guaranteed.",
                "suggestion": "Before: Our synergy. After: Our teamwork.",
            },
            {
                "severity": "high",
                "category": "claim",
                "issue": "'guaranteed' is an absolute claim.",
                "line": 1,
                "excerpt": "Our synergy is guaranteed.",
                "suggestion": "Before: is guaranteed. After: is designed to help.",
            },
        ],
    }
)


def scripted_responses(final_text=FINAL_JSON):
    return [
        response(
            [
                text("Checking the guide and draft."),
                tool_use("tu_1", "parse_guide"),
                tool_use("tu_2", "banned_terms_check"),
                tool_use("tu_3", "claims_flag"),
            ],
            stop_reason="tool_use",
        ),
        response([tool_use("tu_4", "tone_metrics")], stop_reason="tool_use"),
        response([text(final_text)]),
    ]


def test_loop_dispatches_tools_and_terminates():
    client = FakeClient(scripted_responses())
    agent = BrandVoiceAgent(client=client, model="test-model")
    result = agent.run(DRAFT, GUIDE)

    assert len(client.messages.calls) == 3
    assert result.summary.startswith("The draft breaks")
    assert len(result.findings) == 2

    second_call = client.messages.calls[1]
    tool_result_msg = second_call["messages"][-1]
    assert tool_result_msg["role"] == "user"
    results = {r["tool_use_id"]: json.loads(r["content"]) for r in tool_result_msg["content"]}
    assert results["tu_1"]["banned_terms"] == ["synergy"]
    assert results["tu_2"]["hits"][0]["line"] == 1
    assert "teamwork" in results["tu_2"]["hits"][0]["suggestion"]
    assert any(f["match"].lower() == "guaranteed" for f in results["tu_3"]["flags"])


def test_metrics_attached_from_tone_tool():
    client = FakeClient(scripted_responses())
    agent = BrandVoiceAgent(client=client, model="test-model")
    result = agent.run(DRAFT, GUIDE)
    assert result.metrics is not None
    assert result.metrics.sentence_count == 2


def test_findings_ranked_by_severity():
    final = json.dumps(
        {
            "summary": "Mixed severity findings.",
            "findings": [
                {"severity": "low", "category": "tone", "issue": "long sentence", "line": 2},
                {"severity": "high", "category": "claim", "issue": "guaranteed", "line": 1},
            ],
        }
    )
    client = FakeClient(scripted_responses(final))
    agent = BrandVoiceAgent(client=client, model="test-model")
    result = agent.run(DRAFT, GUIDE)
    ranked = result.ranked_findings()
    assert [f.severity for f in ranked] == ["high", "low"]


def test_fallback_when_final_text_is_not_json():
    client = FakeClient(scripted_responses("I could not format the output."))
    agent = BrandVoiceAgent(client=client, model="test-model")
    result = agent.run(DRAFT, GUIDE)
    # Deterministic tool evidence survives: 1 banned term + 1 claim.
    assert len(result.findings) == 2
    categories = {f.category for f in result.findings}
    assert categories == {"banned-term", "claim"}
    assert all(f.severity == "high" for f in result.findings)
    assert result.summary == "I could not format the output."


def test_unknown_tool_reports_error_result():
    client = FakeClient(
        [
            response([tool_use("tu_1", "spellcheck")], stop_reason="tool_use"),
            response([text(FINAL_JSON)]),
        ]
    )
    agent = BrandVoiceAgent(client=client, model="test-model")
    agent.run(DRAFT, GUIDE)
    results = client.messages.calls[1]["messages"][-1]["content"]
    assert results[0]["is_error"] is True


def test_max_iterations_stops_endless_tool_calls():
    endless = [
        response([tool_use(f"tu_{i}", "tone_metrics")], stop_reason="tool_use") for i in range(20)
    ]
    client = FakeClient(endless)
    agent = BrandVoiceAgent(client=client, model="test-model", max_iterations=4)
    result = agent.run(DRAFT, GUIDE)
    assert len(client.messages.calls) == 4
    assert result.metrics is not None


def test_extract_json_handles_fences_and_prose():
    wrapped = "```json\n{\"summary\": \"ok\", \"findings\": []}\n```"
    assert _extract_json(wrapped) == {"summary": "ok", "findings": []}
    prose = "Here is the result: {\"summary\": \"ok\", \"findings\": []} thanks"
    assert _extract_json(prose) == {"summary": "ok", "findings": []}
    assert _extract_json("no json here") is None
    assert _extract_json("") is None
