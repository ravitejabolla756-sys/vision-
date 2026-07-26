from __future__ import annotations

from collections import defaultdict
from statistics import mean
from typing import Any

from visionguard_edge.evaluation.contracts import (
    Box,
    CountPrediction,
    EvaluationClass,
    EvaluationDataset,
    EvaluationPredictionSet,
    EventPrediction,
    GateOutcome,
    GroundTruthEvent,
    GroundTruthLineCrossing,
    ModelPrediction,
    PerformanceMetrics,
    QualityGateConfig,
    TrackPrediction,
)


def box_iou(left: Box, right: Box) -> float:
    x1 = max(left.x, right.x)
    y1 = max(left.y, right.y)
    x2 = min(left.x2, right.x2)
    y2 = min(left.y2, right.y2)
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = left.width * left.height + right.width * right.height - intersection
    return 0.0 if union <= 0.0 else intersection / union


def detection_metrics(
    dataset: EvaluationDataset,
    predictions: list[ModelPrediction],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    ground_truth = _ground_truth_objects(dataset)
    grouped_predictions = _detections_by_sequence_frame(predictions)
    class_names = sorted(
        {item.class_name for item in ground_truth}
        | {prediction.class_name for prediction in predictions}
    )
    per_class: dict[str, Any] = {}
    totals = {"tp": 0, "fp": 0, "fn": 0}
    ious: list[float] = []

    for class_name in class_names:
        gt_class = [item for item in ground_truth if item.class_name == class_name]
        pred_class = [
            prediction for prediction in predictions if prediction.class_name == class_name
        ]
        matches = _match_detections(gt_class, grouped_predictions, class_name, iou_threshold)
        tp = len(matches)
        fp = max(0, len(pred_class) - tp)
        fn = max(0, len(gt_class) - tp)
        class_ious = [match.iou for match in matches]
        totals["tp"] += tp
        totals["fp"] += fp
        totals["fn"] += fn
        ious.extend(class_ious)
        per_class[class_name.value] = {
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
            "precision": _ratio(tp, tp + fp),
            "recall": _ratio(tp, tp + fn),
            "f1": _f1(tp, fp, fn),
            "average_iou": _mean_or_none(class_ious),
            "average_precision": _average_precision(gt_class, pred_class, iou_threshold),
        }

    return {
        "task": "detection",
        "iou_threshold": iou_threshold,
        "precision": _ratio(totals["tp"], totals["tp"] + totals["fp"]),
        "recall": _ratio(totals["tp"], totals["tp"] + totals["fn"]),
        "f1": _f1(totals["tp"], totals["fp"], totals["fn"]),
        "average_iou": _mean_or_none(ious),
        "true_positives": totals["tp"],
        "false_positives": totals["fp"],
        "false_negatives": totals["fn"],
        "per_class": per_class,
        "confidence_calibration": _confidence_calibration(ground_truth, predictions, iou_threshold),
        "confidence_note": (
            "Confidence is evaluated as a model-generated score distribution, not as a "
            "guaranteed real-world probability."
        ),
    }


def tracking_metrics(
    dataset: EvaluationDataset,
    predictions: list[TrackPrediction],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    gt_by_key = _ground_truth_tracks_by_key(dataset)
    pred_by_key = _track_predictions_by_key(predictions)
    id_history: dict[str, list[str | None]] = defaultdict(list)
    idtp = 0
    idfp = 0
    idfn = 0
    duplicate_tracks = 0

    for key, gt_items in gt_by_key.items():
        frame_predictions = pred_by_key.get(key, [])
        used_predictions: set[int] = set()
        for gt in gt_items:
            best_index = None
            best_iou = 0.0
            for index, prediction in enumerate(frame_predictions):
                if index in used_predictions or prediction.class_name != gt.class_name:
                    continue
                current_iou = box_iou(gt.box, prediction.box)
                if current_iou > best_iou:
                    best_iou = current_iou
                    best_index = index
            if best_index is not None and best_iou >= iou_threshold:
                used_predictions.add(best_index)
                idtp += 1
                if gt.anonymous_track_id is not None:
                    id_history[gt.anonymous_track_id].append(frame_predictions[best_index].track_id)
            else:
                idfn += 1
                if gt.anonymous_track_id is not None:
                    id_history[gt.anonymous_track_id].append(None)
        idfp += max(0, len(frame_predictions) - len(used_predictions))
        duplicate_tracks += max(
            0, len(frame_predictions) - len({p.track_id for p in frame_predictions})
        )

    id_switches = 0
    fragmentations = 0
    continuity_values: list[float] = []
    for history in id_history.values():
        previous = None
        matched_segments = 0
        in_segment = False
        matched_count = 0
        for prediction_id in history:
            if prediction_id is None:
                in_segment = False
                continue
            matched_count += 1
            if previous is not None and previous != prediction_id:
                id_switches += 1
            if not in_segment:
                matched_segments += 1
                in_segment = True
            previous = prediction_id
        fragmentations += max(0, matched_segments - 1)
        if history:
            continuity_values.append(matched_count / len(history))

    return {
        "task": "tracking",
        "iou_threshold": iou_threshold,
        "tracking_precision": _ratio(idtp, idtp + idfp),
        "tracking_recall": _ratio(idtp, idtp + idfn),
        "idf1": _ratio(2 * idtp, (2 * idtp) + idfp + idfn),
        "id_switches": id_switches,
        "track_fragmentations": fragmentations,
        "duplicate_tracks": duplicate_tracks,
        "lost_tracks": idfn,
        "track_continuity": _mean_or_none(continuity_values),
    }


def counting_metrics(
    dataset: EvaluationDataset,
    predictions: list[CountPrediction],
) -> dict[str, Any]:
    occupancy_gt = _occupancy_by_sequence_frame_zone(dataset)
    pred_occupancy = _predicted_occupancy_by_key(predictions)
    absolute_errors: list[int] = []
    under_count = 0
    over_count = 0
    for key, expected in occupancy_gt.items():
        observed = pred_occupancy.get(key, 0)
        error = observed - expected
        absolute_errors.append(abs(error))
        under_count += int(error < 0)
        over_count += int(error > 0)

    gt_crossings = _crossings_by_direction(dataset)
    predicted_entries = sum(prediction.entries or 0 for prediction in predictions)
    predicted_exits = sum(prediction.exits or 0 for prediction in predictions)
    gt_entries = len(gt_crossings["entry"])
    gt_exits = len(gt_crossings["exit"])

    return {
        "task": "counting",
        "visible_occupancy": {
            "mean_absolute_error": _mean_or_none([float(value) for value in absolute_errors]),
            "maximum_absolute_error": max(absolute_errors) if absolute_errors else None,
            "under_count_rate": _ratio(under_count, len(absolute_errors)),
            "over_count_rate": _ratio(over_count, len(absolute_errors)),
            "evaluated_points": len(absolute_errors),
        },
        "entry_exit": {
            "entry_precision": _ratio(min(predicted_entries, gt_entries), predicted_entries),
            "entry_recall": _ratio(min(predicted_entries, gt_entries), gt_entries),
            "exit_precision": _ratio(min(predicted_exits, gt_exits), predicted_exits),
            "exit_recall": _ratio(min(predicted_exits, gt_exits), gt_exits),
            "absolute_entry_count_error": abs(predicted_entries - gt_entries),
            "absolute_exit_count_error": abs(predicted_exits - gt_exits),
            "duplicate_crossing_count": max(0, predicted_entries - gt_entries)
            + max(0, predicted_exits - gt_exits),
            "missed_crossing_count": max(0, gt_entries - predicted_entries)
            + max(0, gt_exits - predicted_exits),
        },
        "counting_semantics": (
            "Visible occupancy is evaluated per frame/zone and is not mixed with total "
            "unique visitors. Entry and exit counts are evaluated as crossing deltas."
        ),
    }


def event_metrics(
    dataset: EvaluationDataset,
    predictions: list[EventPrediction],
    *,
    match_tolerance_ms: int = 2000,
) -> dict[str, Any]:
    gt_events = _all_events(dataset)
    per_type: dict[str, dict[str, Any]] = {}
    event_types = sorted(
        {event.event_type for event in gt_events} | {p.event_type for p in predictions}
    )
    total_tp = 0
    total_fp = 0
    total_fn = 0
    delays: list[float] = []

    for event_type in event_types:
        typed_gt = [event for event in gt_events if event.event_type == event_type]
        typed_predictions = [
            prediction for prediction in predictions if prediction.event_type == event_type
        ]
        matched_predictions: set[int] = set()
        typed_delays: list[float] = []
        for gt in typed_gt:
            match_index = _match_event(
                gt, typed_predictions, matched_predictions, match_tolerance_ms
            )
            if match_index is None:
                continue
            matched_predictions.add(match_index)
            delay = _event_start_ms(typed_predictions[match_index]) - _gt_event_start_ms(gt)
            typed_delays.append(float(max(0, delay)))
        tp = len(matched_predictions)
        fp = max(0, len(typed_predictions) - tp)
        fn = max(0, len(typed_gt) - tp)
        total_tp += tp
        total_fp += fp
        total_fn += fn
        delays.extend(typed_delays)
        per_type[event_type.value] = {
            "event_precision": _ratio(tp, tp + fp),
            "event_recall": _ratio(tp, tp + fn),
            "false_alerts": fp,
            "missed_events": fn,
            "average_detection_delay_ms": _mean_or_none(typed_delays),
            "duplicate_events": fp,
        }

    camera_hours = _camera_hours(dataset)
    return {
        "task": "events",
        "event_precision": _ratio(total_tp, total_tp + total_fp),
        "event_recall": _ratio(total_tp, total_tp + total_fn),
        "false_alerts_per_camera_hour": _ratio(total_fp, camera_hours),
        "missed_events": total_fn,
        "average_detection_delay_ms": _mean_or_none(delays),
        "duplicate_events": total_fp,
        "cooldown_effectiveness": (
            "Report duplicate_events and false_alerts_per_camera_hour after applying the "
            "production event stream. Do not alter thresholds merely to pass this gate."
        ),
        "per_event_type": per_type,
    }


def performance_metrics(performance: PerformanceMetrics) -> dict[str, Any]:
    return {
        "task": "performance",
        "model_load_time_ms": performance.model_load_time_ms,
        "warmup_time_ms": performance.warmup_time_ms,
        "average_inference_latency_ms": performance.average_inference_latency_ms,
        "p50_latency_ms": performance.p50_latency_ms,
        "p95_latency_ms": performance.p95_latency_ms,
        "p99_latency_ms": performance.p99_latency_ms,
        "achieved_inference_fps": performance.achieved_inference_fps,
        "average_frame_age_ms": performance.average_frame_age_ms,
        "frames_dropped": performance.frames_dropped,
        "max_queue_depth": performance.max_queue_depth,
        "average_cpu_percent": performance.average_cpu_percent,
        "average_gpu_percent": performance.average_gpu_percent,
        "peak_memory_mb": performance.peak_memory_mb,
        "stream_restart_time_ms": performance.stream_restart_time_ms,
    }


def gate_outcomes(metrics: dict[str, Any], gates: QualityGateConfig) -> list[GateOutcome]:
    outcomes: list[GateOutcome] = []
    occupancy = _nested_float(metrics, ["counting", "visible_occupancy", "mean_absolute_error"])
    entry_precision = _nested_float(metrics, ["counting", "entry_exit", "entry_precision"])
    exit_precision = _nested_float(metrics, ["counting", "entry_exit", "exit_precision"])
    false_alerts = _nested_float(metrics, ["events", "false_alerts_per_camera_hour"])
    p95_latency = _nested_float(metrics, ["performance", "p95_latency_ms"])
    dropped_percent = _dropped_frame_percent(metrics)
    _append_max_gate(outcomes, "max_visible_count_mae", gates.max_visible_count_mae, occupancy)
    _append_min_gate(outcomes, "min_entry_precision", gates.min_entry_precision, entry_precision)
    _append_min_gate(outcomes, "min_exit_precision", gates.min_exit_precision, exit_precision)
    _append_max_gate(
        outcomes,
        "max_false_alerts_per_camera_hour",
        gates.max_false_alerts_per_camera_hour,
        false_alerts,
    )
    _append_max_gate(outcomes, "max_p95_latency_ms", gates.max_p95_latency_ms, p95_latency)
    _append_max_gate(
        outcomes,
        "max_dropped_frame_percentage",
        gates.max_dropped_frame_percentage,
        dropped_percent,
    )
    return outcomes


class _ObjectReference:
    def __init__(
        self, sequence_id: str, frame_key: str, class_name: EvaluationClass, box: Box
    ) -> None:
        self.sequence_id = sequence_id
        self.frame_key = frame_key
        self.class_name = class_name
        self.box = box


class _TrackObjectReference(_ObjectReference):
    def __init__(
        self,
        sequence_id: str,
        frame_key: str,
        class_name: EvaluationClass,
        box: Box,
        anonymous_track_id: str | None,
    ) -> None:
        super().__init__(sequence_id, frame_key, class_name, box)
        self.anonymous_track_id = anonymous_track_id


class _DetectionMatch:
    def __init__(self, iou: float) -> None:
        self.iou = iou


def _ground_truth_objects(dataset: EvaluationDataset) -> list[_ObjectReference]:
    items: list[_ObjectReference] = []
    for sequence in dataset.sequences:
        for frame in sequence.annotations:
            for obj in frame.objects:
                if obj.ignore:
                    continue
                items.append(_ObjectReference(sequence.id, frame.key, obj.class_name, obj.box))
    return items


def _ground_truth_tracks_by_key(
    dataset: EvaluationDataset,
) -> dict[tuple[str, str], list[_TrackObjectReference]]:
    grouped: dict[tuple[str, str], list[_TrackObjectReference]] = defaultdict(list)
    for sequence in dataset.sequences:
        for frame in sequence.annotations:
            for obj in frame.objects:
                if obj.ignore:
                    continue
                grouped[(sequence.id, frame.key)].append(
                    _TrackObjectReference(
                        sequence.id,
                        frame.key,
                        obj.class_name,
                        obj.box,
                        obj.anonymous_track_id,
                    )
                )
    return grouped


def _detections_by_sequence_frame(
    predictions: list[ModelPrediction],
) -> dict[tuple[str, str], list[ModelPrediction]]:
    grouped: dict[tuple[str, str], list[ModelPrediction]] = defaultdict(list)
    for prediction in predictions:
        grouped[(prediction.sequence_id, prediction.frame_key)].append(prediction)
    return grouped


def _track_predictions_by_key(
    predictions: list[TrackPrediction],
) -> dict[tuple[str, str], list[TrackPrediction]]:
    grouped: dict[tuple[str, str], list[TrackPrediction]] = defaultdict(list)
    for prediction in predictions:
        grouped[(prediction.sequence_id, prediction.frame_key)].append(prediction)
    return grouped


def _match_detections(
    ground_truth: list[_ObjectReference],
    grouped_predictions: dict[tuple[str, str], list[ModelPrediction]],
    class_name: EvaluationClass,
    iou_threshold: float,
) -> list[_DetectionMatch]:
    matches: list[_DetectionMatch] = []
    used_prediction_keys: set[tuple[str, str, int]] = set()
    for gt in ground_truth:
        frame_predictions = grouped_predictions.get((gt.sequence_id, gt.frame_key), [])
        best_index = None
        best_iou = 0.0
        for index, prediction in enumerate(frame_predictions):
            key = (prediction.sequence_id, prediction.frame_key, index)
            if key in used_prediction_keys or prediction.class_name != class_name:
                continue
            current_iou = box_iou(gt.box, prediction.box)
            if current_iou > best_iou:
                best_iou = current_iou
                best_index = index
        if best_index is not None and best_iou >= iou_threshold:
            prediction = frame_predictions[best_index]
            used_prediction_keys.add((prediction.sequence_id, prediction.frame_key, best_index))
            matches.append(_DetectionMatch(best_iou))
    return matches


def _average_precision(
    ground_truth: list[_ObjectReference],
    predictions: list[ModelPrediction],
    iou_threshold: float,
) -> float | None:
    if not ground_truth:
        return None
    sorted_predictions = sorted(predictions, key=lambda item: item.confidence, reverse=True)
    grouped: dict[tuple[str, str], list[ModelPrediction]] = defaultdict(list)
    for prediction in sorted_predictions:
        grouped[(prediction.sequence_id, prediction.frame_key)].append(prediction)
    used_gt: set[int] = set()
    tp_values: list[int] = []
    fp_values: list[int] = []
    for prediction in sorted_predictions:
        best_gt_index = None
        best_iou = 0.0
        for index, gt in enumerate(ground_truth):
            if index in used_gt:
                continue
            if gt.sequence_id != prediction.sequence_id or gt.frame_key != prediction.frame_key:
                continue
            current_iou = box_iou(gt.box, prediction.box)
            if current_iou > best_iou:
                best_iou = current_iou
                best_gt_index = index
        if best_gt_index is not None and best_iou >= iou_threshold:
            used_gt.add(best_gt_index)
            tp_values.append(1)
            fp_values.append(0)
        else:
            tp_values.append(0)
            fp_values.append(1)
    cumulative_tp = 0
    cumulative_fp = 0
    previous_recall = 0.0
    ap = 0.0
    for tp, fp in zip(tp_values, fp_values, strict=True):
        cumulative_tp += tp
        cumulative_fp += fp
        recall = cumulative_tp / len(ground_truth)
        precision = _ratio(cumulative_tp, cumulative_tp + cumulative_fp) or 0.0
        ap += precision * max(0.0, recall - previous_recall)
        previous_recall = recall
    return ap


def _confidence_calibration(
    ground_truth: list[_ObjectReference],
    predictions: list[ModelPrediction],
    iou_threshold: float,
) -> list[dict[str, float | int]]:
    bins: list[dict[str, float | int]] = []
    for lower in [value / 10.0 for value in range(0, 10)]:
        upper = lower + 0.1
        bin_predictions = [
            p
            for p in predictions
            if lower <= p.confidence < upper or (upper >= 1.0 and p.confidence == 1.0)
        ]
        if not bin_predictions:
            continue
        ap = _average_precision(ground_truth, bin_predictions, iou_threshold)
        bins.append(
            {
                "confidence_min": lower,
                "confidence_max": upper,
                "prediction_count": len(bin_predictions),
                "matched_fraction": 0.0 if ap is None else ap,
                "average_confidence": mean([p.confidence for p in bin_predictions]),
            }
        )
    return bins


def _occupancy_by_sequence_frame_zone(
    dataset: EvaluationDataset,
) -> dict[tuple[str, str, str | None], int]:
    counts: dict[tuple[str, str, str | None], int] = defaultdict(int)
    for sequence in dataset.sequences:
        for frame in sequence.annotations:
            for obj in frame.objects:
                if obj.ignore or obj.class_name != EvaluationClass.PERSON:
                    continue
                zone_ids: list[str | None] = list(obj.zone_ids) if obj.zone_ids else [None]
                for zone_id in zone_ids:
                    counts[(sequence.id, frame.key, zone_id)] += 1
    return counts


def _predicted_occupancy_by_key(
    predictions: list[CountPrediction],
) -> dict[tuple[str, str, str | None], int]:
    values: dict[tuple[str, str, str | None], int] = {}
    for prediction in predictions:
        if prediction.occupancy is None:
            continue
        frame_key = (
            f"frame:{prediction.frame_number}"
            if prediction.frame_number is not None
            else f"time:{prediction.timestamp_ms}"
        )
        values[(prediction.sequence_id, frame_key, prediction.zone_id)] = prediction.occupancy
    return values


def _crossings_by_direction(dataset: EvaluationDataset) -> dict[str, list[GroundTruthLineCrossing]]:
    crossings: dict[str, list[GroundTruthLineCrossing]] = {"entry": [], "exit": []}
    for sequence in dataset.sequences:
        for crossing in sequence.line_crossings:
            crossings[crossing.direction.value].append(crossing)
    return crossings


def _all_events(dataset: EvaluationDataset) -> list[GroundTruthEvent]:
    events: list[GroundTruthEvent] = []
    for sequence in dataset.sequences:
        events.extend(sequence.events)
    return events


def _match_event(
    gt: GroundTruthEvent,
    predictions: list[EventPrediction],
    used: set[int],
    tolerance_ms: int,
) -> int | None:
    gt_start = _gt_event_start_ms(gt)
    for index, prediction in enumerate(predictions):
        if index in used:
            continue
        if gt.zone_id is not None and prediction.zone_id != gt.zone_id:
            continue
        if abs(_event_start_ms(prediction) - gt_start) <= tolerance_ms:
            return index
    return None


def _gt_event_start_ms(event: GroundTruthEvent) -> int:
    if event.start_timestamp_ms is not None:
        return event.start_timestamp_ms
    return int((event.start_frame_number or 0) * 1000)


def _event_start_ms(event: EventPrediction) -> int:
    if event.start_timestamp_ms is not None:
        return event.start_timestamp_ms
    return int((event.start_frame_number or 0) * 1000)


def _camera_hours(dataset: EvaluationDataset) -> float:
    total_seconds = 0.0
    for sequence in dataset.sequences:
        if sequence.fps and sequence.frame_count:
            total_seconds += sequence.frame_count / sequence.fps
    return total_seconds / 3600.0


def _nested_float(metrics: dict[str, Any], keys: list[str]) -> float | None:
    value: Any = metrics
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _dropped_frame_percent(metrics: dict[str, Any]) -> float | None:
    dropped = _nested_float(metrics, ["performance", "frames_dropped"])
    fps = _nested_float(metrics, ["performance", "achieved_inference_fps"])
    if dropped is None or fps is None or fps <= 0:
        return None
    return 100.0 * dropped / (dropped + fps)


def _append_max_gate(
    outcomes: list[GateOutcome],
    name: str,
    threshold: float | None,
    observed: float | None,
) -> None:
    if threshold is None:
        return
    outcomes.append(
        GateOutcome(
            name=name,
            threshold=threshold,
            observed=observed,
            passed=None if observed is None else observed <= threshold,
            reason="not measured" if observed is None else "observed value must be <= threshold",
        )
    )


def _append_min_gate(
    outcomes: list[GateOutcome],
    name: str,
    threshold: float | None,
    observed: float | None,
) -> None:
    if threshold is None:
        return
    outcomes.append(
        GateOutcome(
            name=name,
            threshold=threshold,
            observed=observed,
            passed=None if observed is None else observed >= threshold,
            reason="not measured" if observed is None else "observed value must be >= threshold",
        )
    )


def _ratio(numerator: float, denominator: float) -> float | None:
    return None if denominator == 0 else numerator / denominator


def _f1(tp: int, fp: int, fn: int) -> float | None:
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    if precision is None or recall is None or precision + recall == 0:
        return None
    return 2 * precision * recall / (precision + recall)


def _mean_or_none(values: list[float]) -> float | None:
    return None if not values else mean(values)


def combined_metrics(
    dataset: EvaluationDataset,
    predictions: EvaluationPredictionSet,
    *,
    include_detection: bool,
    include_tracking: bool,
    include_counting: bool,
    include_events: bool,
) -> dict[str, Any]:
    metrics: dict[str, Any] = {"performance": performance_metrics(predictions.performance)}
    if include_detection:
        metrics["detection"] = detection_metrics(dataset, predictions.detections)
    if include_tracking:
        metrics["tracking"] = tracking_metrics(dataset, predictions.tracks)
    if include_counting:
        metrics["counting"] = counting_metrics(dataset, predictions.counts)
    if include_events:
        metrics["events"] = event_metrics(dataset, predictions.events)
    return metrics
