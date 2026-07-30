from __future__ import annotations

import math
import re
from collections.abc import Mapping

_FORBIDDEN_TOKENS = frozenset(
    {
        "alpr",
        "anpr",
        "authorization",
        "base64",
        "biometric",
        "credential",
        "credentials",
        "face",
        "facial",
        "identity",
        "lpr",
        "password",
        "rtsp",
        "secret",
        "token",
        "username",
    }
)
_FORBIDDEN_TOKEN_PAIRS = frozenset(
    {
        ("license", "plate"),
        ("licence", "plate"),
        ("model", "weights"),
        ("number", "plate"),
        ("person", "id"),
        ("person", "name"),
        ("person", "identifier"),
        ("raw", "frame"),
        ("raw", "tensor"),
        ("video", "bytes"),
    }
)
_UNVALIDATED_AGENT_TOKENS = frozenset(
    {
        "fall",
        "falling",
        "fight",
        "fighting",
        "fire",
        "firearm",
        "firearms",
        "gun",
        "guns",
        "helmet",
        "helmets",
        "ppe",
        "smoke",
        "weapon",
        "weapons",
    }
)


def _key_tokens(key: object) -> tuple[str, ...]:
    snake_case = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(key).strip())
    return tuple(token for token in re.split(r"[^a-zA-Z0-9]+", snake_case.lower()) if token)


def _contains_token_pair(tokens: tuple[str, ...], pairs: frozenset[tuple[str, str]]) -> bool:
    return any(pair in pairs for pair in zip(tokens, tokens[1:], strict=False))


def _is_forbidden_key(key: object) -> bool:
    tokens = _key_tokens(key)
    return bool(_FORBIDDEN_TOKENS.intersection(tokens)) or _contains_token_pair(
        tokens, _FORBIDDEN_TOKEN_PAIRS
    )


def validate_safe_text(
    value: str,
    *,
    reject_unvalidated_capabilities: bool = False,
) -> str:
    tokens = _key_tokens(value)
    if _FORBIDDEN_TOKENS.intersection(tokens) or _contains_token_pair(
        tokens, _FORBIDDEN_TOKEN_PAIRS
    ):
        raise ValueError("identities, credentials, private streams, and raw media are not accepted")
    if reject_unvalidated_capabilities and _UNVALIDATED_AGENT_TOKENS.intersection(tokens):
        raise ValueError("the requested monitoring capability is not approved")
    return value


def validate_safe_mapping(
    value: Mapping[str, object],
    *,
    depth: int = 0,
    reject_unvalidated_capabilities: bool = False,
) -> dict[str, object]:
    if depth > 4:
        raise ValueError("mapping nesting is too deep")
    if len(value) > 100:
        raise ValueError("mapping must contain at most 100 keys")

    safe: dict[str, object] = {}
    for key, item in value.items():
        if _is_forbidden_key(key):
            raise ValueError(
                "identities, credentials, private streams, and raw media are not accepted"
            )
        if isinstance(item, Mapping):
            safe[str(key)] = validate_safe_mapping(
                item,
                depth=depth + 1,
                reject_unvalidated_capabilities=reject_unvalidated_capabilities,
            )
        elif isinstance(item, list):
            if len(item) > 100:
                raise ValueError("mapping lists must contain at most 100 values")
            if any(isinstance(member, Mapping | list) for member in item):
                raise ValueError("mapping lists must contain scalar values")
            safe[str(key)] = [
                validate_safe_text(
                    member,
                    reject_unvalidated_capabilities=reject_unvalidated_capabilities,
                )
                if isinstance(member, str)
                else member
                for member in item
            ]
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError("mapping numbers must be finite")
            safe[str(key)] = item
        elif isinstance(item, str):
            safe[str(key)] = validate_safe_text(
                item,
                reject_unvalidated_capabilities=reject_unvalidated_capabilities,
            )
        elif isinstance(item, int | bool) or item is None:
            safe[str(key)] = item
        else:
            raise ValueError("mapping contains an unsupported value")
    return safe
