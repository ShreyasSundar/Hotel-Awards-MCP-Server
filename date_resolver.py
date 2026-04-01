import re
from datetime import date, timedelta

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}

# Cap result sets to prevent overwhelming users with too many options
MAX_WINDOWS = 8


def _unrecognized(query: str) -> None:
    raise ValueError(
        f"Unrecognized date query: {query!r}. "
        "Try 'a weekend in May', 'early June' (with nights=N), or '3 nights in June'."
    )


def _today() -> date:
    return date.today()


def resolve_date_windows(query: str, nights: int | None) -> list[tuple[str, str]]:
    """
    Returns list of (check_in YYYY-MM-DD, check_out YYYY-MM-DD) tuples.
    Raises ValueError if query is unrecognizable or nights is required but missing.
    """
    q = query.strip().lower()
    today = _today()

    # Pattern: "a weekend in <month>" or "weekends in <month>"
    m = re.match(r"(?:a\s+)?weekends?\s+in\s+(\w+)", q)
    if m:
        month_name = m.group(1)
        month_num = MONTHS.get(month_name)
        if month_num is None:
            _unrecognized(query)
        return _weekend_windows(month_num, today)

    # Pattern: "early/mid/late <month>"
    m = re.match(r"(early|mid|late)\s+(\w+)", q)
    if m:
        period, month_name = m.group(1), m.group(2)
        month_num = MONTHS.get(month_name)
        if month_num is None:
            _unrecognized(query)
        if nights is None:
            raise ValueError(f"nights required for query: {query!r}. Provide nights=N where N > 0.")
        return _period_windows(month_num, period, nights, today)

    # Pattern: "<N> nights/days in <month>"
    m = re.match(r"(\d+)\s+(?:nights?|days?)\s+in\s+(\w+)", q)
    if m:
        n, month_name = int(m.group(1)), m.group(2)
        month_num = MONTHS.get(month_name)
        if month_num is None:
            _unrecognized(query)
        year = today.year
        if date(year, month_num, _month_end_day(year, month_num)) < today:
            year += 1
        return _weekly_windows(month_num, 1, _month_end_day(year, month_num), n, today, year)

    # Pattern: "<month>" alone
    if q in MONTHS:
        if nights is None:
            raise ValueError(f"nights required for query: {query!r}. Provide nights=N where N > 0.")
        month_num = MONTHS[q]
        year = today.year
        if date(year, month_num, _month_end_day(year, month_num)) < today:
            year += 1
        return _weekly_windows(month_num, 1, _month_end_day(year, month_num), nights, today, year)

    _unrecognized(query)


def _month_end_day(year: int, month: int) -> int:
    """Last day of month."""
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - timedelta(days=1)).day


def _weekend_windows(month: int, today: date) -> list[tuple[str, str]]:
    """All Fri-Sun (2-night) windows in the given month of the current year."""
    year = today.year
    # If the entire month has already passed, use next year
    if date(year, month, _month_end_day(year, month)) < today:
        year += 1
    windows = []
    d = date(year, month, 1)
    end = date(year, month, _month_end_day(year, month))
    while d <= end:
        if d.weekday() == 4:  # Friday
            check_out = d + timedelta(days=2)
            if d >= today:
                windows.append((_fmt(d), _fmt(check_out)))
                if len(windows) >= MAX_WINDOWS:
                    break
        d += timedelta(days=1)
    return windows


def _period_windows(month: int, period: str, nights: int, today: date) -> list[tuple[str, str]]:
    """Mon-start windows within the named period of the month."""
    year = today.year
    # If the entire month has already passed, use next year
    if date(year, month, _month_end_day(year, month)) < today:
        year += 1
    end_day = _month_end_day(year, month)
    if period == "early":
        start_day, stop_day = 1, min(10, end_day)
    elif period == "mid":
        start_day, stop_day = 11, min(20, end_day)
    else:  # late
        start_day, stop_day = 21, end_day
    return _weekly_windows(month, start_day, stop_day, nights, today, year)


def _weekly_windows(
    month: int,
    start_day: int,
    stop_day: int,
    nights: int,
    today: date,
    year: int,
) -> list[tuple[str, str]]:
    """Generate Mon-start windows of `nights` length within [start_day, stop_day]."""
    windows = []
    d = date(year, month, start_day)
    # Advance to first Monday on or after start_day
    while d.weekday() != 0:
        d += timedelta(days=1)
    end = date(year, month, stop_day)
    while d <= end:
        check_out = d + timedelta(days=nights)
        if d >= today:
            windows.append((_fmt(d), _fmt(check_out)))
            if len(windows) >= MAX_WINDOWS:
                break
        d += timedelta(weeks=1)
    return windows


def _fmt(d: date) -> str:
    return d.isoformat()
