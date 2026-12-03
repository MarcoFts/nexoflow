"""Parser y calculador seguro de expresiones cron POSIX con soporte de zona horaria."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _parse_cron_field(
    field: str, min_val: int, max_val: int, *, allow_seven: bool = False
) -> set[int]:
    """Convierte un campo cron (*, */n, a-b, a-b/n, a,b) a un conjunto de enteros válidos."""
    if not field:
        raise ValueError("Campo cron vacío.")

    values: set[int] = set()
    for part in field.split(","):
        step = 1
        base = part
        if "/" in part:
            pieces = part.split("/")
            if len(pieces) != 2 or not pieces[1].isdigit():
                raise ValueError(f"Paso cron inválido en '{part}'.")
            step = int(pieces[1])
            if step <= 0:
                raise ValueError(f"El paso cron debe ser mayor que cero en '{part}'.")
            base = pieces[0]

        if base == "*":
            start, end = min_val, max_val
        elif "-" in base:
            bounds = base.split("-")
            if len(bounds) != 2 or not bounds[0].isdigit() or not bounds[1].isdigit():
                raise ValueError(f"Rango cron inválido en '{part}'.")
            start, end = int(bounds[0]), int(bounds[1])
        else:
            if not base.isdigit():
                raise ValueError(f"Valor cron inválido en '{part}'.")
            num = int(base)
            if allow_seven and num == 7:
                num = 0
            if num < min_val or num > max_val:
                raise ValueError(f"Valor cron fuera de rango ({min_val}-{max_val}): '{part}'.")
            values.add(num)
            continue

        if allow_seven and end == 7:
            end = 7
        if start < min_val or end > (7 if allow_seven else max_val) or start > end:
            raise ValueError(f"Rango cron fuera de límites ({min_val}-{max_val}): '{part}'.")

        for item in range(start, end + 1, step):
            values.add(0 if (allow_seven and item == 7) else item)

    if not values:
        raise ValueError(f"El campo cron '{field}' no produjo valores.")
    return values


def parse_cron_expression(expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int]]:
    """Valida y descompone una expresión cron de 5 campos (min hora dom mes dow)."""
    parts = expr.strip().split()
    if len(parts) != 5:
        raise ValueError(
            "La expresión cron debe tener exactamente 5 campos (min hora día mes día_sem)."
        )
    minutes = _parse_cron_field(parts[0], 0, 59)
    hours = _parse_cron_field(parts[1], 0, 23)
    days = _parse_cron_field(parts[2], 1, 31)
    months = _parse_cron_field(parts[3], 1, 12)
    weekdays = _parse_cron_field(parts[4], 0, 6, allow_seven=True)
    return minutes, hours, days, months, weekdays


def validate_cron_expression(expr: str) -> str:
    """Valida una expresión cron de 5 campos y retorna su forma normalizada."""
    cleaned = " ".join(expr.strip().split())
    parse_cron_expression(cleaned)
    return cleaned


def validate_timezone(tz_name: str) -> ZoneInfo:
    """Valida que el nombre de zona horaria IANA exista en el sistema."""
    cleaned = (tz_name or "UTC").strip()
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Zona horaria IANA inválida: '{cleaned}'.") from exc


def compute_next_run(expr: str, tz_name: str = "UTC", after: datetime | None = None) -> datetime:
    """Calcula la próxima fecha/hora UTC coincidente con la expresión cron dada."""
    minutes, hours, days, months, weekdays = parse_cron_expression(expr)
    tz = validate_timezone(tz_name)
    base_utc = (after or datetime.now(tz=UTC)).astimezone(tz)
    candidate = base_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)

    # Buscar hasta 366 días hacia adelante (~527,040 minutos) de forma acotada
    limit = candidate + timedelta(days=366)
    while candidate <= limit:
        if candidate.month not in months:
            if candidate.month == 12:
                candidate = candidate.replace(
                    year=candidate.year + 1, month=1, day=1, hour=0, minute=0
                )
            else:
                candidate = candidate.replace(month=candidate.month + 1, day=1, hour=0, minute=0)
            continue

        # Convención POSIX: isoweekday() % 7 mapea domingo (7) a 0 y lunes..sábado a 1..6
        cron_dow = candidate.isoweekday() % 7
        if candidate.day not in days or cron_dow not in weekdays:
            candidate = (candidate + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        if candidate.hour not in hours:
            candidate = (candidate + timedelta(hours=1)).replace(minute=0)
            continue

        if candidate.minute not in minutes:
            candidate = candidate + timedelta(minutes=1)
            continue

        return candidate.astimezone(UTC)

    raise ValueError("No se encontró una próxima ejecución válida en los próximos 366 días.")
