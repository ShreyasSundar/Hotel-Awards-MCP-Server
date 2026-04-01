#!/usr/bin/env python3
"""Hyatt MCP server — find_hyatt_options tool."""

from mcp.server.fastmcp import FastMCP
import geocoder
import date_resolver
import hyatt_client
import valuation

mcp = FastMCP("hyatt")


@mcp.tool()
def find_hyatt_options(
    location: str,
    check_in: str = "",
    check_out: str = "",
    date_query: str = "",
    nights: int = 0,
    radius_miles: float = 15.0,
) -> str:
    """
    Find Hyatt hotels near a location and evaluate cash vs. points value.

    Provide either check_in + check_out (YYYY-MM-DD) OR date_query
    (e.g. 'a weekend in May', 'early June', '3 nights in July').
    When date_query implies no fixed duration, also provide nights.
    """
    has_explicit_dates = bool(check_in and check_out)
    has_query = bool(date_query)

    if has_explicit_dates and has_query:
        return "Provide either check_in + check_out or date_query, not both."
    if not has_explicit_dates and not has_query:
        return "Provide either check_in + check_out or date_query."

    try:
        geocoder.geocode(location)
    except ValueError as e:
        return str(e)

    if has_explicit_dates:
        windows = [(check_in, check_out)]
    else:
        try:
            windows = date_resolver.resolve_date_windows(
                date_query, nights if nights > 0 else None
            )
        except ValueError as e:
            return str(e)
        if not windows:
            return f"All windows for '{date_query}' are in the past."

    hotels_by_window: dict[tuple[str, str], list] = {}
    for ci, co in windows:
        try:
            hotels = hyatt_client.search_hotels(location, ci, co, radius_miles)
        except hyatt_client.HyattCaptureError as e:
            return str(e)
        hotels_by_window[(ci, co)] = hotels

    if len(windows) == 1:
        ci, co = windows[0]
        options = valuation.evaluate_options(hotels_by_window[(ci, co)], ci, co)
        return valuation.format_response(options, location)
    else:
        matrix = valuation.evaluate_matrix(hotels_by_window)
        return valuation.format_matrix(matrix, location)


if __name__ == "__main__":
    mcp.run()
