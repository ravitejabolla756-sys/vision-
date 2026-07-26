from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from visionguard_edge.evaluation.contracts import (
    EvaluationDataset,
    EvaluationPredictionSet,
    EvaluationResult,
    QualityGateConfig,
)


class EvaluationIOError(RuntimeError):
    pass


def load_dataset(path: Path) -> EvaluationDataset:
    return _load_model(path, EvaluationDataset)


def load_predictions(path: Path) -> EvaluationPredictionSet:
    return _load_model(path, EvaluationPredictionSet)


def load_gate_config(path: Path | None) -> QualityGateConfig:
    if path is None:
        return QualityGateConfig()
    return _load_model(path, QualityGateConfig)


def load_previous_result(path: Path | None) -> EvaluationResult | None:
    if path is None:
        return None
    return _load_model(path, EvaluationResult)


def write_json(path: Path, payload: BaseModel | dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, BaseModel):
        content = payload.model_dump_json(indent=2)
    else:
        content = json.dumps(payload, indent=2, sort_keys=True)
    path.write_text(f"{content}\n", encoding="utf-8")


def _load_model[T: BaseModel](path: Path, model_type: type[T]) -> T:
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        return model_type.model_validate(data)
    except FileNotFoundError as exc:
        raise EvaluationIOError(f"Evaluation file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise EvaluationIOError(f"Evaluation file is not valid JSON: {path}") from exc
    except ValidationError as exc:
        raise EvaluationIOError(f"Evaluation file failed schema validation: {path}: {exc}") from exc
