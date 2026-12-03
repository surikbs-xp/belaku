"""Verified MCX holiday sessions for Silver execution."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger(__name__)

MCX_HOLIDAY_URL = (
    "https://www.mcxindia.com/market-operations/"
    "trading-surveillance/trading-holidays"
)
IST = timezone(timedelta(hours=5, minutes=30), name="IST")
DEFAULT_CALENDAR_PATH = Path(__file__).resolve().parent / "data" / "mcx_holidays.json"


class MCXHolidayCalendar:
    """Holiday sessions loaded from the checked-in, exchange-published calendar."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else DEFAULT_CALENDAR_PATH
        self.coverage_start: Optional[date] = None
        self.coverage_through: Optional[date] = None
        self._holidays: dict[date, dict[str, Any]] = {}
        self._source: Optional[str] = None
        self._error: Optional[str] = None
        self._load()

    def _load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("calendar document must be an object")
            coverage_start = date.fromisoformat(payload["coverage_start"])
            coverage_through = date.fromisoformat(payload["coverage_through"])
            rows = payload["holidays"]
            if not isinstance(rows, dict) or coverage_start > coverage_through:
                raise ValueError("invalid coverage range or holiday list")

            holidays: dict[date, dict[str, Any]] = {}
            for raw_day, row in rows.items():
                day = date.fromisoformat(str(raw_day))
                if not coverage_start <= day <= coverage_through:
                    raise ValueError(f"{day} falls outside the declared coverage")
                if (
                    not isinstance(row, dict)
                    or not str(row.get("name") or "").strip()
                    or type(row.get("morning_open")) is not bool
                    or type(row.get("evening_open")) is not bool
                ):
                    raise ValueError(f"invalid holiday session for {day}")
                holidays[day] = {
                    "name": str(row["name"]).strip(),
                    "morning_open": row["morning_open"],
                    "evening_open": row["evening_open"],
                }
            if not holidays:
                raise ValueError("calendar contains no holidays")
        except (OSError, KeyError, TypeError, ValueError) as exc:
            self._error = f"{type(exc).__name__}: {exc}"
            log.error("MCX holiday calendar unavailable at %s: %s", self.path, exc)
            return

        self.coverage_start = coverage_start
        self.coverage_through = coverage_through
        self._holidays = holidays
        self._source = str(payload.get("source") or MCX_HOLIDAY_URL)

    @property
    def available(self) -> bool:
        return self.coverage_start is not None and self.coverage_through is not None

    def covers(self, day: date) -> bool:
        return bool(
            self.available
            and self.coverage_start <= day <= self.coverage_through
        )

    def holiday(self, day: date) -> Optional[dict[str, Any]]:
        row = self._holidays.get(day)
        return dict(row) if row else None

    def status(self, day: Optional[date] = None) -> dict[str, Any]:
        target = day or datetime.now(IST).date()
        row = self.holiday(target) if self.covers(target) else None
        return {
            "available": self.available,
            "covered": self.covers(target),
            "coverage_start": self.coverage_start.isoformat() if self.coverage_start else None,
            "coverage_through": self.coverage_through.isoformat() if self.coverage_through else None,
            "source": self._source,
            "error": self._error,
            "holiday": row,
        }


_calendar: Optional[MCXHolidayCalendar] = None


def get_mcx_calendar() -> MCXHolidayCalendar:
    global _calendar
    if _calendar is None:
        _calendar = MCXHolidayCalendar()
    return _calendar


def reset_mcx_calendar() -> None:
    global _calendar
    _calendar = None


def live_calendar_error(day: Optional[date] = None) -> Optional[str]:
    """Explain why LIVE cannot rely on the current MCX calendar date."""
    target = day or datetime.now(IST).date()
    calendar = get_mcx_calendar()
    status = calendar.status(target)
    if not status["available"]:
        return f"MCX LIVE blocked: holiday calendar unavailable ({status['error'] or 'not loaded'})"
    if not status["covered"]:
        return (
            "MCX LIVE blocked: holiday calendar verified only through "
            f"{status['coverage_through']}; update it before trading {target.year}"
        )
    return None


__all__ = [
    "MCXHolidayCalendar",
    "get_mcx_calendar",
    "live_calendar_error",
    "reset_mcx_calendar",
]
