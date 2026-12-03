"""Procesador declarativo de normalización, enmascaramiento PII y calidad de datos."""

import re
from decimal import Decimal
from typing import Any

MAX_RECORDS_PER_RUN = 200

ALLOWED_TRANSFORMS = frozenset(
    {
        "trim",
        "lower",
        "upper",
        "collapse_whitespace",
        "normalize_email",
        "to_number",
        "to_boolean",
        "default_value",
        "mask_pii",
        "rename",
    }
)

ALLOWED_CHECKS = frozenset(
    {
        "required",
        "type_check",
        "min_value",
        "max_value",
        "allowed_values",
        "max_length",
    }
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_pipeline_spec(
    rules: list[dict[str, Any]],
    quality_checks: list[dict[str, Any]],
) -> None:
    """Valida que reglas y checks pertenezcan a la lista blanca declarativa."""
    if not isinstance(rules, list) or not isinstance(quality_checks, list):
        raise ValueError("Las reglas y validaciones deben ser listas JSON.")

    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError(f"La regla #{idx + 1} debe ser un objeto JSON.")
        field = str(rule.get("field", "")).strip()
        op = str(rule.get("operation", "")).strip()
        if not field or op not in ALLOWED_TRANSFORMS:
            raise ValueError(f"Operación de transformación no permitida en regla #{idx + 1}: {op}")

    for idx, check in enumerate(quality_checks):
        if not isinstance(check, dict):
            raise ValueError(f"El check #{idx + 1} debe ser un objeto JSON.")
        field = str(check.get("field", "")).strip()
        chk = str(check.get("check", "")).strip()
        if not field or chk not in ALLOWED_CHECKS:
            raise ValueError(f"Regla de calidad no permitida en check #{idx + 1}: {chk}")


def _mask_pii_value(value: Any) -> str:
    """Enmascara correos o cadenas sensibles preservando solo pistas mínimas."""
    raw = str(value)
    if "@" in raw:
        local, domain = raw.split("@", 1)
        prefix = local[:1] if local else "*"
        return f"{prefix}***@{domain}"
    if len(raw) <= 4:
        return "***"
    return f"***{raw[-4:]}"


def apply_rules_to_record(
    record: dict[str, Any],
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aplica reglas declarativas sobre una copia del registro sin ejecutar código."""
    out = dict(record)
    for rule in rules:
        field = str(rule.get("field", "")).strip()
        op = str(rule.get("operation", "")).strip()
        if not field or op not in ALLOWED_TRANSFORMS:
            continue

        if op == "default_value":
            if out.get(field) is None or out.get(field) == "":
                out[field] = rule.get("value")
            continue

        if field not in out or out[field] is None:
            continue

        val = out[field]
        if op == "trim":
            out[field] = str(val).strip()
        elif op == "lower":
            out[field] = str(val).lower()
        elif op == "upper":
            out[field] = str(val).upper()
        elif op == "collapse_whitespace":
            out[field] = " ".join(str(val).split())
        elif op == "normalize_email":
            out[field] = str(val).strip().lower()
        elif op == "to_number":
            try:
                num = float(val)
                out[field] = int(num) if num.is_integer() else num
            except (TypeError, ValueError):
                pass
        elif op == "to_boolean":
            if isinstance(val, bool):
                out[field] = val
            else:
                low = str(val).strip().lower()
                if low in {"true", "1", "yes", "si", "sí"}:
                    out[field] = True
                elif low in {"false", "0", "no"}:
                    out[field] = False
        elif op == "mask_pii":
            out[field] = _mask_pii_value(val)
        elif op == "rename":
            target_field = str(rule.get("target_field", "")).strip()
            if target_field:
                out[target_field] = out.pop(field)

    return out


def evaluate_quality_checks(
    record: dict[str, Any],
    checks: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Evalúa reglas declarativas de calidad de datos y retorna las incidencias."""
    issues: list[dict[str, str]] = []
    for chk in checks:
        field = str(chk.get("field", "")).strip()
        kind = str(chk.get("check", "")).strip()
        val = record.get(field)

        if kind == "required":
            if val is None or (isinstance(val, str) and not val.strip()):
                issues.append(
                    {
                        "field": field,
                        "check": kind,
                        "message": f"El campo '{field}' es obligatorio.",
                    }
                )
            continue

        if val is None:
            continue

        if kind == "type_check":
            expected = str(chk.get("expected_type", "string"))
            valid = True
            if expected == "string":
                valid = isinstance(val, str)
            elif expected == "number":
                valid = isinstance(val, int | float) and not isinstance(val, bool)
            elif expected == "boolean":
                valid = isinstance(val, bool)
            elif expected == "email":
                valid = isinstance(val, str) and bool(_EMAIL_RE.match(val))
            if not valid:
                issues.append(
                    {
                        "field": field,
                        "check": kind,
                        "message": f"'{field}' no cumple tipo '{expected}'.",
                    }
                )
        elif kind in {"min_value", "max_value"}:
            try:
                num = float(val)
                limit = float(chk.get("value"))
            except (TypeError, ValueError):
                issues.append(
                    {
                        "field": field,
                        "check": kind,
                        "message": f"'{field}' no es numérico para '{kind}'.",
                    }
                )
                continue
            if (kind == "min_value" and num < limit) or (kind == "max_value" and num > limit):
                issues.append(
                    {
                        "field": field,
                        "check": kind,
                        "message": f"'{field}' ({num}) incumple {kind}={limit}.",
                    }
                )
        elif kind == "allowed_values":
            allowed = chk.get("values") or []
            if val not in allowed:
                issues.append(
                    {
                        "field": field,
                        "check": kind,
                        "message": f"'{field}' contiene un valor fuera de catálogo.",
                    }
                )
        elif kind == "max_length":
            max_len = int(chk.get("value", 255))
            if len(str(val)) > max_len:
                issues.append(
                    {
                        "field": field,
                        "check": kind,
                        "message": f"'{field}' excede longitud máxima ({max_len}).",
                    }
                )
    return issues


def run_data_pipeline_records(
    records: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    quality_checks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Procesa un lote acotado de registros y calcula el quality_score."""
    validate_pipeline_spec(rules, quality_checks)
    bounded = records[:MAX_RECORDS_PER_RUN]
    normalized_records: list[dict[str, Any]] = []
    all_issues: list[dict[str, Any]] = []
    valid_count = 0

    for idx, rec in enumerate(bounded):
        clean = apply_rules_to_record(rec if isinstance(rec, dict) else {}, rules)
        issues = evaluate_quality_checks(clean, quality_checks)
        normalized_records.append(clean)
        if issues:
            all_issues.append({"record_index": idx, "errors": issues})
        else:
            valid_count += 1

    total = len(bounded)
    invalid_count = total - valid_count
    score = (
        (Decimal(valid_count * 100) / Decimal(total)).quantize(Decimal("0.01"))
        if total > 0
        else Decimal("100.00")
    )
    return {
        "records_in": total,
        "records_valid": valid_count,
        "records_invalid": invalid_count,
        "quality_score": score,
        "normalized_records": normalized_records,
        "issues": all_issues,
    }
