# brandvoice-agent

Reviews marketing copy against a brand guide and returns severity-ranked findings with rewrite suggestions.

[![ci](https://github.com/mattritterspach-personal/brandvoice-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/mattritterspach-personal/brandvoice-agent/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## What it does

- Parses a brand guide (markdown or YAML-ish sections): voice adjectives, banned terms, preferred replacements, reading level target.
- Finds banned terms in a draft with exact line numbers and the guide's preferred replacement.
- Measures tone: average sentence length, passive voice ratio, jargon density.
- Flags unsubstantiated claims: best, #1, guaranteed, proven, and percentage figures with no citation nearby.
- Returns findings ranked by severity, each with a before and after rewrite suggestion.

## How it works

The agent binds the guide and draft server-side, then runs a tool loop. The model calls the deterministic tools by name, each `tool_use` block is dispatched to a pure-Python handler, and `tool_result` blocks are fed back until the model stops calling tools. The final reply is parsed into a `ReviewResult` pydantic model. If the model's output cannot be parsed, the deterministic tool hits are returned as findings, so tool evidence is never lost.

```
guide.md + draft.md -> BrandVoiceAgent loop
  parse_guide -> banned_terms_check / tone_metrics / claims_flag
  -> ReviewResult (summary, ranked findings, tone metrics)
```

## Quickstart

```bash
pip install -e .
export ANTHROPIC_API_KEY=sk-ant-...
brandvoice-agent review examples/sample_draft.md --guide examples/brand_guide.md
```

Example output:

```
The draft conflicts with the guide's plain, direct voice. It contains four
banned terms and several claims that need substantiation.

[HIGH] banned-term (line 4): Uses banned term 'revolutionary'.
  > Our revolutionary automation builder lets you leverage
  Suggestion: Before: Our revolutionary automation builder. After: Our automation builder.
[HIGH] claim (line 5): percentage claim with no citation nearby
  > proven workflows that save teams 40% of their admin time.
  Suggestion: Cite the source study or remove the figure.

Tone: 21.0 words/sentence, passive 0%, jargon density 0.049
```

Add `--json` for machine-readable output.

## Tools

| Tool | What it does |
| --- | --- |
| `parse_guide` | Parses the brand guide into voice adjectives, banned terms, preferred replacements, and a reading level target. |
| `banned_terms_check` | Scans the draft for banned terms, reporting 1-indexed line numbers, excerpts, and preferred replacements. |
| `tone_metrics` | Computes average sentence length, passive voice ratio, and jargon density with the matched terms. |
| `claims_flag` | Flags superlatives and unsubstantiated claims, including uncited percentage figures, with line numbers. |

## Part of the Forgeline suite

brandvoice-agent is one specialist in the Forgeline suite, a full-suite AI marketing agency built as composable agents, with agency-os as the orchestrator that routes campaign tasks across the suite.

## License

MIT
