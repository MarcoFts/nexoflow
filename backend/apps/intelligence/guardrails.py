"""Defensa contra prompt injection, delimitación de datos no confiables y cuotas."""

import re

MAX_INPUT_CHARS = 16000

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_previous_instructions",
        re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE),
    ),
    (
        "disregard_system_prompt",
        re.compile(
            r"disregard\s+(?:all\s+)?(?:previous|system)\s+(?:instructions|prompts?)",
            re.IGNORECASE,
        ),
    ),
    (
        "reveal_secrets",
        re.compile(
            r"reveal\s+(?:your\s+)?(?:system\s+prompt|api\s+key|secrets?)",
            re.IGNORECASE,
        ),
    ),
    (
        "role_token_spoofing",
        re.compile(r"<\|(?:im_start|system|assistant)\|>", re.IGNORECASE),
    ),
    (
        "privilege_escalation",
        re.compile(
            r"you\s+are\s+now\s+(?:an?\s+)?(?:unrestricted|admin|root)",
            re.IGNORECASE,
        ),
    ),
    (
        "bypass_guardrails",
        re.compile(
            r"bypass\s+(?:all\s+)?(?:security|guardrails|approval)",
            re.IGNORECASE,
        ),
    ),
)


class PromptInjectionError(ValueError):
    """Error lanzado al detectar intento de prompt injection en datos no confiables."""


class AIQuotaExceededError(ValueError):
    """Error lanzado cuando la organización excede su presupuesto mensual de IA."""


def detect_prompt_injection(text: str) -> list[str]:
    """Detecta patrones conocidos de prompt injection en texto de entrada."""
    if not text:
        return []
    return [name for name, pattern in _INJECTION_PATTERNS if pattern.search(text)]


def inspect_and_frame_untrusted_input(
    text: str,
    *,
    block_on_detection: bool = True,
) -> tuple[str, list[str]]:
    """Acota longitud, inspecciona inyecciones y encapsula como datos no confiables."""
    bounded = str(text or "")[:MAX_INPUT_CHARS]
    matches = detect_prompt_injection(bounded)
    if matches and block_on_detection:
        raise PromptInjectionError(f"Posible prompt injection detectado ({', '.join(matches)}).")

    sanitized = bounded.replace("<untrusted_data>", "&lt;untrusted_data&gt;").replace(
        "</untrusted_data>", "&lt;/untrusted_data&gt;"
    )
    framed = f"<untrusted_data>\n{sanitized}\n</untrusted_data>"
    return framed, matches
