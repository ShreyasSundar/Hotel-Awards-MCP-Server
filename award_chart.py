from datetime import date

CURRENT_AWARD_CHART = {
    1: {"off_peak": 3000,  "standard": 3500,  "peak": 6500},
    2: {"off_peak": 5000,  "standard": 6500,  "peak": 9500},
    3: {"off_peak": 7000,  "standard": 9000,  "peak": 15000},
    4: {"off_peak": 9000,  "standard": 12000, "peak": 18000},
    5: {"off_peak": 13000, "standard": 17000, "peak": 23000},
    6: {"off_peak": 17000, "standard": 21000, "peak": 29000},
    7: {"off_peak": 21000, "standard": 25000, "peak": 35000},
    8: {"off_peak": 30000, "standard": 40000, "peak": 45000},
}

NEW_AWARD_CHART_BOUNDS = {
    1: {"lowest": 3000,  "top": 9000},
    2: {"lowest": 6000,  "top": 15000},
    3: {"lowest": 8000,  "top": 20000},
    4: {"lowest": 12000, "top": 25000},
    5: {"lowest": 15000, "top": 35000},
    6: {"lowest": 20000, "top": 40000},
    7: {"lowest": 25000, "top": 55000},
    8: {"lowest": 35000, "top": 75000},
}

MAY_2026 = date(2026, 5, 1)


def get_fallback_points(category: int, check_in: date) -> int | tuple[int, int]:
    """
    Returns estimated points cost for fallback use.
    - Before May 2026: returns standard tier points as single int
    - May 2026+: returns (lowest, top) tuple representing the range
    """
    if category not in CURRENT_AWARD_CHART:
        raise ValueError(f"Unknown Hyatt category: {category!r}. Expected 1–8.")
    if check_in < MAY_2026:
        return CURRENT_AWARD_CHART[category]["standard"]
    bounds = NEW_AWARD_CHART_BOUNDS[category]
    return (bounds["lowest"], bounds["top"])
