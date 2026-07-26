from __future__ import annotations

import platform
import uuid
from pathlib import Path
from typing import Literal, TypedDict, cast

from visionguard_edge.evaluation.contracts import (
    EvaluationResult,
    EvaluationRun,
    QualityGateConfig,
)
from visionguard_edge.evaluation.io import (
    EvaluationIOError,
    load_dataset,
    load_gate_config,
    load_predictions,
    load_previous_result,
)
from visionguard_edge.evaluation.metrics import combined_metrics, gate_outcomes
from visionguard_edge.evaluation.reporting import write_reports


class EvaluationError(RuntimeError):
    pass


EvaluationTask = Literal["detection", "tracking", "counting", "events", "report"]


class MetricTaskFlags(TypedDict):
    include_detection: bool
    include_tracking: bool
    include_counting: bool
    include_events: bool


def run_offline_evaluation(
    *,
    task: str,
    annotation_path: Path,
    prediction_path: Path,
    output_dir: Path,
    gate_config_path: Path | None = None,
    previous_result_path: Path | None = None,
    model_path: Path | None = None,
    model_checksum: str | None = None,
    deterministic_seed: int | None = None,
    max_frames: int | None = None,
    runtime_provider: str | None = None,
) -> dict[str, object]:
    try:
        dataset = load_dataset(annotation_path)
        predictions = load_predictions(prediction_path)
        gates = load_gate_config(gate_config_path)
        previous = load_previous_result(previous_result_path)
    except EvaluationIOError as exc:
        raise EvaluationError(str(exc)) from exc

    evaluation_task = _coerce_task(task)
    task_flags = _task_flags(evaluation_task)
    model_checksum_value = model_checksum or predictions.model_checksum
    run = EvaluationRun(
        run_id=f"eval-{uuid.uuid4()}",
        task=evaluation_task,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        model_name=predictions.model_name,
        model_version=predictions.model_version,
        model_checksum=model_checksum_value,
        thresholds={"detection_iou": 0.5, "tracking_iou": 0.5},
        hardware={"platform": platform.platform(), "processor": platform.processor()},
        runtime_provider=runtime_provider or predictions.runtime_provider,
        deterministic_seed=deterministic_seed,
        max_frames=max_frames,
        gate_config=gates,
    )
    metrics = combined_metrics(dataset, predictions, **task_flags)
    outcomes = gate_outcomes(metrics, gates)
    result = EvaluationResult(
        run=run,
        metrics=metrics,
        gate_outcomes=outcomes,
        known_limitations=_known_limitations(model_path, gates),
        compared_to_run_id=None if previous is None else previous.run.run_id,
    )
    report_paths = write_reports(result, output_dir)
    return {
        "status": "ok",
        "task": evaluation_task,
        "run_id": result.run.run_id,
        "reports": report_paths,
        "gates_configured": len(outcomes),
        "gates_passed": sum(1 for outcome in outcomes if outcome.passed is True),
        "gates_not_measured": sum(1 for outcome in outcomes if outcome.passed is None),
    }


def _coerce_task(task: str) -> EvaluationTask:
    if task in {"detection", "tracking", "counting", "events", "report"}:
        return cast(EvaluationTask, task)
    raise EvaluationError(f"Unsupported evaluation task: {task}")


def _task_flags(task: EvaluationTask) -> MetricTaskFlags:
    if task == "detection":
        return {
            "include_detection": True,
            "include_tracking": False,
            "include_counting": False,
            "include_events": False,
        }
    if task == "tracking":
        return {
            "include_detection": False,
            "include_tracking": True,
            "include_counting": False,
            "include_events": False,
        }
    if task == "counting":
        return {
            "include_detection": False,
            "include_tracking": False,
            "include_counting": True,
            "include_events": False,
        }
    if task == "events":
        return {
            "include_detection": False,
            "include_tracking": False,
            "include_counting": False,
            "include_events": True,
        }
    return {
        "include_detection": True,
        "include_tracking": True,
        "include_counting": True,
        "include_events": True,
    }


def _known_limitations(model_path: Path | None, gates: QualityGateConfig) -> list[str]:
    limitations = [
        (
            "This offline evaluation consumes supplied annotations and predictions; it does "
            "not download model artifacts."
        ),
        "Detector confidence is reported as a model-generated score, not calibrated probability.",
    ]
    if model_path is None:
        limitations.append(
            "No model path was supplied, so this run did not prove model artifact execution."
        )
    if gates == QualityGateConfig():
        limitations.append("No quality gates were configured for this run.")
    return limitations
