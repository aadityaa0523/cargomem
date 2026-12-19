"""Local-only checks for the synthetic DHL trace. No device authentication."""

import csv
from datetime import datetime, timedelta
from io import StringIO
from math import isfinite
import re

from backend.models.schemas import LoggerReport


HEADERS = ("timestamp", "temperature_c", "logger_serial")
INTERVAL_MINUTES = 15
STAMP = re.compile(
    r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?"
    r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)"
)


def read_logger_csv(text: str) -> LoggerReport:
    """Estimate cumulative time outside 2–8 °C from consecutive observations.

    Carry each reading forward only to the next measurement. The final row
    contributes to the observed peak but has no duration of its own.
    """
    if len(text) > 150_000 or len(text.encode("utf-8")) > 150_000:
        raise ValueError("The logger file exceeds the 150 KB limit.")
    reader = csv.reader(StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    try:
        header = [h.strip() for h in next(reader, [])]
        if sorted(header) != sorted(HEADERS):
            raise ValueError("Use exactly these CSV columns: " + ", ".join(HEADERS))

        samples: list[tuple[datetime, float]] = []
        serial = ""
        for number, values in enumerate(reader, start=2):
            if len(samples) >= 2_000:
                raise ValueError("Only files with up to 2,000 readings are supported.")
            if len(values) != len(HEADERS):
                raise ValueError(f"Row {number} must contain three fields.")
            row = dict(zip(header, (v.strip() for v in values)))
            raw_time = row["timestamp"]
            if not STAMP.fullmatch(raw_time) or raw_time.endswith("-00:00"):
                raise ValueError(f"Row {number} needs an ISO timestamp with a UTC offset such as +05:30 or Z.")
            try:
                timestamp = datetime.fromisoformat(raw_time)
            except ValueError as exc:
                raise ValueError(f"Row {number} has an invalid date or time.") from exc
            if samples and timestamp - samples[-1][0] != timedelta(minutes=INTERVAL_MINUTES):
                raise ValueError(f"Row {number} breaks the continuous 15-minute sequence. Check for gaps or duplicates.")

            try:
                temperature = float(row["temperature_c"])
                if not isfinite(temperature) or "_" in row["temperature_c"]:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"Row {number} needs a finite numeric temperature in °C.") from exc
            token = row["logger_serial"]
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", token):
                raise ValueError(f"Row {number} needs a valid logger serial number.")
            if serial and token != serial:
                raise ValueError(f"Row {number} changes logger serial. Use a single device per file.")
            serial = token
            samples.append((timestamp, temperature))
    except csv.Error as exc:
        raise ValueError("Malformed logger CSV. Check quoting and delimiters.") from exc

    if len(samples) < 5:
        raise ValueError("Attach at least five readings at 15-minute intervals.")
    intervals = sum(temperature < 2 or temperature > 8 for _, temperature in samples[:-1])
    return LoggerReport(
        readings=len(samples),
        temperatures_c=[temperature for _, temperature in samples],
        serial=serial,
        peak_c=max(temperature for _, temperature in samples),
        excursion_minutes=INTERVAL_MINUTES * intervals,
        start=samples[0][0].isoformat(),
        end=samples[-1][0].isoformat(),
    )
