from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _pytest.monkeypatch import MonkeyPatch
from pytest import CaptureFixture

from visionguard_edge.cli import main
from visionguard_edge.evaluation.contracts import (
    EvaluationDataset,
    EvaluationPredictionSet,
    QualityGateConfig,
)
from visionguard_edge.evaluation.metrics import combined_metrics, gate_outcomes
from visionguard_edge.evaluation.runner import run_offline_evaluation


def _dataset_payload() -> dict[str, Any]:
    return {
        "format": "visionos-eval-coco-mot-v1",
        "dataset_id": "fixture-school-hall",
        "dataset_version": "2026.07.fixture",
        "source_policy": "synthetic_fixture",
        "sequences": [
            {
                "id": "seq-1",
                "video_path": "synthetic://two-frame-fixture",
                "license": "synthetic test fixture",
                "fps": 10.0,
                "frame_count": 20,
                "annotations": [
                    {
                        "frame_number": 0,
                        "objects": [
                            {
                                "id": "gt-person-1-f0",
                                "class_name": "person",
                                "anonymous_track_id": "anon-1",
                                "box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.4},
                                "zone_ids": ["zone-a"],
                                "occlusion": "none",
                            }
                        ],
                    },
                    {
                        "frame_number": 1,
                        "objects": [
                            {
                                "id": "gt-person-1-f1",
                                "class_name": "person",
                                "anonymous_track_id": "anon-1",
                                "box": {"x": 0.12, "y": 0.1, "width": 0.2, "height": 0.4},
                                "zone_ids": ["zone-a"],
                                "occlusion": "partial",
                            },
                            {
                                "id": "gt-person-2-f1",
                                "class_name": "person",
                                "anonymous_track_id": "anon-2",
                                "box": {"x": 0.6, "y": 0.1, "width": 0.2, "height": 0.4},
                                "zone_ids": ["zone-a"],
                                "occlusion": "none",
                            },
                        ],
                    },
                ],
                "tracks": [
                    {
                        "anonymous_track_id": "anon-1",
                        "class_name": "person",
                        "first_frame_number": 0,
                        "last_frame_number": 1,
                    }
                ],
                "line_crossings": [
                    {
                        "id": "entry-1",
                        "anonymous_track_id": "anon-1",
                        "line_id": "main-door",
                        "direction": "entry",
                        "frame_number": 0,
                    },
                    {
                        "id": "exit-1",
                        "anonymous_track_id": "anon-2",
                        "line_id": "main-door",
                        "direction": "exit",
                        "frame_number": 1,
                    },
                ],
                "events": [
                    {
                        "id": "crowd-1",
                        "event_type": "crowd",
                        "zone_id": "zone-a",
                        "start_timestamp_ms": 1000,
                        "end_timestamp_ms": 2000,
                    }
                ],
            }
        ],
    }


def _prediction_payload() -> dict[str, Any]:
    return {
        "format": "visionos-eval-predictions-v1",
        "model_name": "fixture-detector",
        "model_version": "0.0.fixture",
        "model_checksum": "fixture-sha256",
        "runtime_provider": "fake-provider",
        "detections": [
            {
                "sequence_id": "seq-1",
                "frame_number": 0,
                "class_name": "person",
                "confidence": 0.9,
                "box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.4},
            },
            {
                "sequence_id": "seq-1",
                "frame_number": 1,
                "class_name": "person",
                "confidence": 0.8,
                "box": {"x": 0.12, "y": 0.1, "width": 0.2, "height": 0.4},
            },
            {
                "sequence_id": "seq-1",
                "frame_number": 1,
                "class_name": "car",
                "confidence": 0.7,
                "box": {"x": 0.3, "y": 0.2, "width": 0.2, "height": 0.2},
            },
        ],
        "tracks": [
            {
                "sequence_id": "seq-1",
                "frame_number": 0,
                "class_name": "person",
                "confidence": 0.9,
                "track_id": "track-a",
                "box": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.4},
            },
            {
                "sequence_id": "seq-1",
                "frame_number": 1,
                "class_name": "person",
                "confidence": 0.8,
                "track_id": "track-b",
                "box": {"x": 0.12, "y": 0.1, "width": 0.2, "height": 0.4},
            },
        ],
        "counts": [
            {
                "sequence_id": "seq-1",
                "frame_number": 0,
                "zone_id": "zone-a",
                "occupancy": 1,
                "entries": 1,
                "exits": 0,
            },
            {
                "sequence_id": "seq-1",
                "frame_number": 1,
                "zone_id": "zone-a",
                "occupancy": 1,
            },
        ],
        "events": [
            {
                "sequence_id": "seq-1",
                "event_type": "crowd",
                "confidence": 0.75,
                "zone_id": "zone-a",
                "start_timestamp_ms": 1500,
                "end_timestamp_ms": 2200,
            }
        ],
        "performance": {
            "average_inference_latency_ms": 8.0,
            "p95_latency_ms": 12.0,
            "frames_dropped": 1,
            "achieved_inference_fps": 10.0,
        },
    }


def test_evaluation_metrics_are_deterministic() -> None:
    dataset = EvaluationDataset.model_validate(_dataset_payload())
    predictions = EvaluationPredictionSet.model_validate(_prediction_payload())

    metrics = combined_metrics(
        dataset,
        predictions,
        include_detection=True,
        include_tracking=True,
        include_counting=True,
        include_events=True,
    )

    assert metrics["detection"]["true_positives"] == 2
    assert metrics["detection"]["false_positives"] == 1
    assert metrics["detection"]["false_negatives"] == 1
    assert metrics["tracking"]["id_switches"] == 1
    assert metrics["counting"]["visible_occupancy"]["mean_absolute_error"] == 0.5
    assert metrics["counting"]["entry_exit"]["missed_crossing_count"] == 1
    assert metrics["events"]["event_precision"] == 1.0
    assert metrics["performance"]["p95_latency_ms"] == 12.0


def test_quality_gates_do_not_claim_unmeasured_success() -> None:
    dataset = EvaluationDataset.model_validate(_dataset_payload())
    predictions = EvaluationPredictionSet.model_validate(_prediction_payload())
    metrics = combined_metrics(
        dataset,
        predictions,
        include_detection=False,
        include_tracking=False,
        include_counting=True,
        include_events=False,
    )
    gates = QualityGateConfig(
        max_visible_count_mae=0.25,
        min_entry_precision=0.9,
        max_false_alerts_per_camera_hour=0.1,
    )

    outcomes = gate_outcomes(metrics, gates)

    by_name = {outcome.name: outcome for outcome in outcomes}
    assert by_name["max_visible_count_mae"].passed is False
    assert by_name["min_entry_precision"].passed is True
    assert by_name["max_false_alerts_per_camera_hour"].passed is None


def test_offline_runner_writes_json_and_markdown_reports(tmp_path: Path) -> None:
    annotation_path = tmp_path / "annotations.json"
    prediction_path = tmp_path / "predictions.json"
    gate_path = tmp_path / "gates.json"
    annotation_path.write_text(json.dumps(_dataset_payload()), encoding="utf-8")
    prediction_path.write_text(json.dumps(_prediction_payload()), encoding="utf-8")
    gate_path.write_text(
        json.dumps({"max_visible_count_mae": 1.0, "max_p95_latency_ms": 20.0}),
        encoding="utf-8",
    )

    result = run_offline_evaluation(
        task="report",
        annotation_path=annotation_path,
        prediction_path=prediction_path,
        output_dir=tmp_path / "out",
        gate_config_path=gate_path,
        deterministic_seed=7,
        runtime_provider="fake-provider",
    )

    assert result["status"] == "ok"
    reports = result["reports"]
    assert isinstance(reports, dict)
    markdown_path = reports["markdown"]
    assert isinstance(markdown_path, str)
    report_path = Path(markdown_path)
    report_text = report_path.read_text(encoding="utf-8")
    assert "does not label any model production-ready automatically" in report_text
    assert "fixture-detector" in report_text


def test_markdown_report_keeps_confidence_language() -> None:
    dataset = EvaluationDataset.model_validate(_dataset_payload())
    predictions = EvaluationPredictionSet.model_validate(_prediction_payload())
    metrics = combined_metrics(
        dataset,
        predictions,
        include_detection=True,
        include_tracking=False,
        include_counting=False,
        include_events=False,
    )
    assert "model-generated score" in metrics["detection"]["confidence_note"]


def test_evaluate_cli_runs_without_edge_identity(
    capsys: CaptureFixture[str],
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    annotation_path = tmp_path / "annotations.json"
    prediction_path = tmp_path / "predictions.json"
    annotation_path.write_text(json.dumps(_dataset_payload()), encoding="utf-8")
    prediction_path.write_text(json.dumps(_prediction_payload()), encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        [
            "visionguard-edge",
            "evaluate",
            "detection",
            "--annotation-path",
            str(annotation_path),
            "--prediction-path",
            str(prediction_path),
            "--output-directory",
            str(tmp_path / "out"),
            "--provider",
            "fake-provider",
        ],
    )

    exit_code = main()

    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["status"] == "ok"
    assert output["task"] == "detection"
