"""Shared request parsing / validation helpers."""
import json

from .errors import ValidationError


def parse(request, required=()):
    """Parse a JSON-object request string and check the required keys are present."""
    try:
        data = json.loads(request) if isinstance(request, (str, bytes)) else request
    except (TypeError, ValueError):
        raise ValidationError("request is not valid JSON")
    if not isinstance(data, dict):
        raise ValidationError("request must be a JSON object")
    for key in required:
        if data.get(key) is None:
            raise ValidationError(f"'{key}' is required")
    return data


def text(value, field, max_len, required=True):
    """Validate a string field: type, non-blank (if required) and max length."""
    if not isinstance(value, str):
        raise ValidationError(f"'{field}' must be a string")
    value = value.strip()
    if required and not value:
        raise ValidationError(f"'{field}' must not be empty")
    if len(value) > max_len:
        raise ValidationError(f"'{field}' can be at most {max_len} characters")
    return value


def dumps(obj) -> str:
    return json.dumps(obj)
