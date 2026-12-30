"""Minimal JSON Schema checker for run results and hub requests. No extra deps."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parent.parent


class SchemaError(ValueError):
    pass


def load_schema(name: str) -> Dict[str, Any]:
    path = REPO_ROOT / "schemas" / name
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def validate(instance: Any, schema: Dict[str, Any], path: str = "$") -> None:
    expected_type = schema.get("type")
    if expected_type is not None and not _type_ok(instance, expected_type):
        raise SchemaError(f"{path}: expected {expected_type}, got {type(instance).__name__}")

    if "enum" in schema and instance not in schema["enum"]:
        raise SchemaError(f"{path}: {instance!r} not in enum {schema['enum']}")

    if "const" in schema and instance != schema["const"]:
        raise SchemaError(f"{path}: expected const {schema['const']!r}")

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                raise SchemaError(f"{path}: missing required property {key!r}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in properties:
                validate(value, properties[key], f"{path}.{key}")
            elif additional is False:
                raise SchemaError(f"{path}: unexpected property {key!r}")
            elif isinstance(additional, dict):
                validate(value, additional, f"{path}.{key}")

    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            validate(item, schema["items"], f"{path}[{i}]")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise SchemaError(f"{path}: shorter than minLength {schema['minLength']}")
        if "pattern" in schema:
            if re.search(schema["pattern"], instance) is None:
                raise SchemaError(f"{path}: does not match pattern {schema['pattern']}")


def _type_ok(instance: Any, expected: Any) -> bool:
    if isinstance(expected, list):
        return any(_type_ok(instance, item) for item in expected)
    mapping = {
        "object": dict,
        "array": list,
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "null": type(None),
    }
    py = mapping.get(expected)
    if py is None:
        return True
    if expected == "integer" and isinstance(instance, bool):
        return False
    if expected == "number" and isinstance(instance, bool):
        return False
    return isinstance(instance, py)


def validate_run_result(result: Dict[str, Any]) -> None:
    validate(result, load_schema("run_result.schema.json"))


def validate_run_request(request: Dict[str, Any]) -> None:
    validate(request, load_schema("fusion_run_request.schema.json"))


def validate_hub_request_schema(request: Dict[str, Any]) -> None:
    validate(request, load_schema("hub_request.schema.json"))


def validate_hypothesis_record_schema(record: Dict[str, Any]) -> None:
    validate(record, load_schema("hypothesis_record.schema.json"))
