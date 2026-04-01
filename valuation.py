"""Hyatt hotel valuation: CPP evaluation, matrix, cash fallback, and formatting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from award_chart import get_fallback_points
from hyatt_client import HyattHotel

CPP_THRESHOLD = 2.0      # >= this -> "Book with points"
MIN_CPP_THRESHOLD = 1.0  # below this for ALL options -> cash fallback


@dataclass
class HotelOption:
    hotel: HyattHotel
    nights: int
    total_cash: float | None
    total_points: int | None  # None when points_source == "fallback_range" (range unknown)
    cpp: float | tuple[float, float] | None
    points_source: str   # "live" | "fallback_standard" | "fallback_range" | "unavailable"
    recommendation: str  # "Book with points" | "Pay cash" | "Check Hyatt.com"


def _cpp_sort_key(option: HotelOption) -> float:
    """Sort key for CPP: use cpp[0] for tuple, cpp for float, -inf for None."""
    if option.cpp is None:
        return float("-inf")
    if isinstance(option.cpp, tuple):
        return option.cpp[0]
    return option.cpp


def evaluate_options(
    hotels: list[HyattHotel],
    check_in: str,
    check_out: str,
) -> list[HotelOption]:
    """Evaluate each hotel and return sorted list of HotelOption (CPP descending, None last)."""
    check_in_date = date.fromisoformat(check_in)
    check_out_date = date.fromisoformat(check_out)
    nights = (check_out_date - check_in_date).days

    results: list[HotelOption] = []

    for hotel in hotels:
        cash_rate = hotel.cash_rate

        # Determine points and source
        if hotel.award_points is not None:
            pts = hotel.award_points
            points_source = "live"
        elif cash_rate is not None:
            fallback = get_fallback_points(hotel.category, check_in_date)
            if isinstance(fallback, tuple):
                pts = fallback
                points_source = "fallback_range"
            else:
                pts = fallback
                points_source = "fallback_standard"
        else:
            pts = None
            points_source = "unavailable"

        # Compute CPP
        if cash_rate is not None and pts is not None:
            if isinstance(pts, tuple):
                lowest, top = pts
                # cpp_low = conservative bound (using more points = lower CPP)
                cpp_low = (cash_rate / top) * 100
                cpp_high = (cash_rate / lowest) * 100
                cpp: float | tuple[float, float] | None = (cpp_low, cpp_high)
            else:
                cpp = (cash_rate / pts) * 100
        else:
            cpp = None

        # Recommendation
        if cpp is None:
            recommendation = "Check Hyatt.com"
        elif isinstance(cpp, tuple):
            recommendation = "Book with points" if cpp[0] >= CPP_THRESHOLD else "Pay cash"
        else:
            recommendation = "Book with points" if cpp >= CPP_THRESHOLD else "Pay cash"

        # Totals
        total_cash = cash_rate * nights if cash_rate is not None else None
        if isinstance(pts, int):
            total_points = pts * nights
        else:
            total_points = None

        results.append(HotelOption(
            hotel=hotel,
            nights=nights,
            total_cash=total_cash,
            total_points=total_points,
            cpp=cpp,
            points_source=points_source,
            recommendation=recommendation,
        ))

    results.sort(key=_cpp_sort_key, reverse=True)
    return results


def evaluate_matrix(
    hotels_by_window: dict[tuple[str, str], list[HyattHotel]],
) -> dict[tuple[str, str], list[HotelOption]]:
    """Evaluate options for each check-in/check-out window."""
    return {
        (ci, co): evaluate_options(hotels, ci, co)
        for (ci, co), hotels in hotels_by_window.items()
    }


def _cash_fallback_score(hotel: HyattHotel) -> float:
    """Score for cash fallback: lower rate + high rating wins."""
    if hotel.cash_rate is None or hotel.cash_rate == 0:
        return 0.0
    rating_bonus = 1.2 if (hotel.rating is not None and hotel.rating >= 4.0) else 1.0
    return (1 / hotel.cash_rate) * rating_bonus


def _fmt_cpp(cpp: float | tuple[float, float] | None) -> str:
    """Format CPP for display."""
    if cpp is None:
        return "—"
    if isinstance(cpp, tuple):
        return f"{cpp[0]:.2f}–{cpp[1]:.2f}"
    return f"{cpp:.2f}"


def _fmt_date_range(check_in: str, check_out: str) -> str:
    """Format date range like 'May 1–3'."""
    ci = date.fromisoformat(check_in)
    co = date.fromisoformat(check_out)
    month = ci.strftime("%b")
    if ci.month == co.month and ci.year == co.year:
        return f"{month} {ci.day}–{co.day}"
    return f"{month} {ci.day}–{co.strftime('%b')} {co.day}"


def _has_any_cpp_above_min(options: list[HotelOption]) -> bool:
    """Return True if any option has CPP >= MIN_CPP_THRESHOLD."""
    for o in options:
        if o.cpp is None:
            continue
        cpp_val = o.cpp[0] if isinstance(o.cpp, tuple) else o.cpp
        if cpp_val >= MIN_CPP_THRESHOLD:
            return True
    return False


def format_response(options: list[HotelOption], location: str) -> str:
    """Format evaluation results as markdown."""
    if not options:
        return f"No Hyatt properties found near {location}."

    lines: list[str] = []

    # Markdown table
    header = "| Hotel | Cat | Dist | Cash/night | Points/night | CPP | Rec |"
    sep    = "|-------|-----|------|------------|--------------|-----|-----|"
    lines.append(header)
    lines.append(sep)

    for o in options:
        hotel = o.hotel
        cash_str = f"{hotel.currency} {hotel.cash_rate:.0f}" if hotel.cash_rate is not None else "—"
        pts_str = f"{o.total_points // o.nights:,}" if o.total_points is not None else "—"
        cpp_str = _fmt_cpp(o.cpp)
        dist_str = f"{hotel.distance_miles:.1f} mi"
        lines.append(
            f"| {hotel.name} | {hotel.category} | {dist_str} | {cash_str} | {pts_str} | {cpp_str} | {o.recommendation} |"
        )

    lines.append("")

    # Recommendation section
    if _has_any_cpp_above_min(options):
        best = next(
            (o for o in options if o.recommendation == "Book with points"),
            None,
        )
        if best:
            cpp_val = _fmt_cpp(best.cpp)
            lines.append(f"**Recommendation:** Book **{best.hotel.name}** with points")
            lines.append(f"- CPP: {cpp_val} | Points/night: {best.total_points // best.nights if best.total_points else '—'} | Cash/night: {best.hotel.currency} {best.hotel.cash_rate:.0f}" if best.hotel.cash_rate else f"- CPP: {cpp_val}")
        else:
            # All CPPs are between 1.0 and 2.0 — not worth points at current rates
            top = max(options, key=_cpp_sort_key)
            cpp_s = _fmt_cpp(top.cpp)
            lines.append(
                f"Best CPP: {top.hotel.name} at {cpp_s} — below the 2.0 threshold. "
                "Pay cash or wait for better rates."
            )
    else:
        # Cash fallback
        candidates = [o for o in options if o.hotel.cash_rate is not None]
        if candidates:
            best_cash = max(candidates, key=lambda o: _cash_fallback_score(o.hotel))
            lines.append(
                f"No award options meet the {MIN_CPP_THRESHOLD:.1f} CPP minimum. "
                f"Best cash value: **{best_cash.hotel.name}** at "
                f"{best_cash.hotel.currency} {best_cash.hotel.cash_rate:.0f}/night"
            )
        else:
            lines.append(f"No award options meet the {MIN_CPP_THRESHOLD:.1f} CPP minimum.")

    return "\n".join(lines)


def format_matrix(
    matrix: dict[tuple[str, str], list[HotelOption]],
    location: str,
) -> str:
    """Format multi-window matrix as markdown."""
    # Collect all unique hotels by property_id (preserve first-seen order)
    all_hotels: dict[str, HyattHotel] = {}
    for options in matrix.values():
        for o in options:
            if o.hotel.property_id not in all_hotels:
                all_hotels[o.hotel.property_id] = o.hotel

    if not all_hotels:
        return f"No Hyatt properties found near {location}."

    # Sort windows chronologically
    windows = sorted(matrix.keys())

    # Build option lookup: (property_id, window) -> HotelOption
    option_lookup: dict[tuple[str, tuple[str, str]], HotelOption] = {}
    for window, options in matrix.items():
        for o in options:
            option_lookup[(o.hotel.property_id, window)] = o

    # Column headers: date range labels
    col_labels = [_fmt_date_range(ci, co) for ci, co in windows]

    # Build table
    lines: list[str] = [f"## Hyatt options near {location}\n"]

    header_cols = " | ".join(col_labels)
    lines.append(f"| Hotel | Cat | {header_cols} |")
    sep_cols = " | ".join(["---"] * len(windows))
    lines.append(f"|-------|-----|{sep_cols}|")

    for pid, hotel in all_hotels.items():
        cells: list[str] = []
        for window in windows:
            o = option_lookup.get((pid, window))
            if o is None:
                cells.append("—")
            else:
                if o.hotel.cash_rate is not None:
                    cash_str = f"{o.hotel.currency} {o.hotel.cash_rate:.0f}"
                else:
                    cash_str = "—"
                cpp_str = _fmt_cpp(o.cpp)
                star = "*" if o.recommendation == "Book with points" else ""
                cells.append(f"{cash_str} / {cpp_str}cpp{star}" if o.hotel.cash_rate else "—")
        row_cols = " | ".join(cells)
        lines.append(f"| {hotel.name} | {hotel.category} | {row_cols} |")

    lines.append("")
    lines.append("_\\* = ≥ 2.0 CPP (book with points). — = unavailable._")
    lines.append("")

    # Recommendation section
    all_options = [o for opts in matrix.values() for o in opts]
    if _has_any_cpp_above_min(all_options):
        best = max(
            (o for o in all_options if o.cpp is not None),
            key=_cpp_sort_key,
        )
        # Find which window this best option belongs to
        best_window = next(
            window for window, opts in matrix.items()
            if any(id(o) == id(best) for o in opts)
        )
        window_label = _fmt_date_range(*best_window)
        cpp_str = _fmt_cpp(best.cpp)
        lines.append(
            f"**Recommendation:** Book **{best.hotel.name}** with points for {window_label} "
            f"({cpp_str} CPP)"
        )
    else:
        candidates = [o for o in all_options if o.hotel.cash_rate is not None]
        if candidates:
            best_cash = max(candidates, key=lambda o: _cash_fallback_score(o.hotel))
            lines.append(
                f"No award options meet the {MIN_CPP_THRESHOLD:.1f} CPP minimum. "
                f"Best cash value: **{best_cash.hotel.name}** at "
                f"{best_cash.hotel.currency} {best_cash.hotel.cash_rate:.0f}/night"
            )
        else:
            lines.append(f"No award options meet the {MIN_CPP_THRESHOLD:.1f} CPP minimum.")

    return "\n".join(lines)
