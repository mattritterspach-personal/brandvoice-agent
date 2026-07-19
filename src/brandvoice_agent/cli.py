"""Click CLI for brandvoice-agent."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from .agent import BrandVoiceAgent, ReviewError


@click.group()
@click.version_option(package_name="brandvoice-agent")
def main() -> None:
    """brandvoice-agent: review copy against a brand guide."""


@main.command()
@click.argument("draft_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--guide", "guide_path", required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Path to the brand guide (markdown or YAML-ish sections).")
@click.option("--model", default=None, help="Model id, defaults to AGENT_MODEL env or claude-sonnet-4-5.")
@click.option("--max-iterations", default=10, show_default=True, help="Agent loop iteration cap.")
@click.option("--json", "as_json", is_flag=True, help="Print the full result as JSON.")
def review(draft_path: Path, guide_path: Path, model: str | None,
           max_iterations: int, as_json: bool) -> None:
    """Review DRAFT_PATH against a brand guide and print ranked findings."""
    draft = draft_path.read_text(encoding="utf-8")
    guide = guide_path.read_text(encoding="utf-8")
    agent = BrandVoiceAgent(model=model, max_iterations=max_iterations)
    try:
        result = agent.run(draft, guide)
    except ReviewError as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json:
        click.echo(json.dumps(result.model_dump(), indent=2))
        return
    click.echo(result.summary)
    click.echo()
    findings = result.ranked_findings()
    if not findings:
        click.echo("No findings.")
        return
    for finding in findings:
        location = f"line {finding.line}" if finding.line is not None else "general"
        click.echo(f"[{finding.severity.upper()}] {finding.category} ({location}): {finding.issue}")
        if finding.excerpt:
            click.echo(f"  > {finding.excerpt}")
        if finding.suggestion:
            click.echo(f"  Suggestion: {finding.suggestion}")
    if result.metrics:
        m = result.metrics
        click.echo()
        click.echo(
            f"Tone: {m.avg_sentence_length} words/sentence, "
            f"passive {m.passive_voice_ratio:.0%}, jargon density {m.jargon_density}"
        )


if __name__ == "__main__":
    sys.exit(main())
