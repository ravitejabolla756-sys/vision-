from __future__ import annotations

from pathlib import Path
from typing import Any

from visionguard_edge.evaluation.contracts import EvaluationResult
from visionguard_edge.evaluation.io import write_json


def write_reports(result: EvaluationResult, output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "evaluation-result.json"
    markdown_path = output_dir / "evaluation-report.md"
    write_json(json_path, result)
    markdown_path.write_text(markdown_report(result), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(markdown_path)}


def markdown_report(result: EvaluationResult) -> str:
    run = result.run
    lines = [
        "# Vision OS AI Evaluation Report",
        "",
        (
            "This report is evidence for a specific evaluation run. It does not label any "
            "model production-ready automatically."
        ),
        "",
        "## Run",
        "",
        f"- Run ID: `{run.run_id}`",
        f"- Task: `{run.task}`",
        f"- Dataset: `{run.dataset_id}` version `{run.dataset_version}`",
        (
            f"- Model: `{run.model_name or 'not specified'}` version "
            f"`{run.model_version or 'not specified'}`"
        ),
        f"- Model checksum: `{run.model_checksum or 'not specified'}`",
        f"- Runtime provider: `{run.runtime_provider or 'not specified'}`",
        "",
        "## Metrics",
        "",
    ]
    lines.extend(_metrics_block(result.metrics))
    lines.extend(["", "## Quality Gates", ""])
    if result.gate_outcomes:
        for gate in result.gate_outcomes:
            status = (
                "not measured" if gate.passed is None else ("passed" if gate.passed else "failed")
            )
            lines.append(
                f"- `{gate.name}`: {status}; observed `{gate.observed}`, "
                f"threshold `{gate.threshold}`"
            )
    else:
        lines.append("- No gates configured.")
    lines.extend(["", "## Known Limitations", ""])
    if result.known_limitations:
        lines.extend(f"- {item}" for item in result.known_limitations)
    else:
        lines.append("- No additional limitations were supplied for this run.")
    lines.extend(["", "## Failed Sequences", ""])
    if result.failed_sequences:
        lines.extend(f"- `{item}`" for item in result.failed_sequences)
    else:
        lines.append("- None reported.")
    if result.compared_to_run_id:
        lines.extend(
            [
                "",
                "## Regression Comparison",
                "",
                f"- Compared to run: `{result.compared_to_run_id}`",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def _metrics_block(metrics: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for section, value in metrics.items():
        lines.append(f"### {section.replace('_', ' ').title()}")
        lines.append("")
        if isinstance(value, dict):
            lines.extend(_dict_lines(value))
        else:
            lines.append(f"- Value: `{value}`")
        lines.append("")
    return lines


def _dict_lines(value: dict[str, Any], prefix: str = "") -> list[str]:
    lines: list[str] = []
    for key, item in value.items():
        label = f"{prefix}{key}"
        if isinstance(item, dict):
            lines.extend(_dict_lines(item, prefix=f"{label}."))
        elif isinstance(item, list):
            lines.append(f"- {label}: {len(item)} item(s)")
        else:
            lines.append(f"- {label}: `{item}`")
    return lines
