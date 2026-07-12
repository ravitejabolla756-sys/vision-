from __future__ import annotations


def validate_password_strength(value: str) -> str:
    has_upper = any(character.isupper() for character in value)
    has_digit = any(character.isdigit() for character in value)
    if not has_upper or not has_digit:
        raise ValueError("password must include at least one uppercase character and one digit")
    return value
