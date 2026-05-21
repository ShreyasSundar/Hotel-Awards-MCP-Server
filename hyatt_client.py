"""Hyatt hotel search client with 4-hour file cache and browser capture fallback."""

from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

CACHE_DIR = Path.home() / ".hyatt-mcp" / "cache"
CACHE_TTL = 14400  # 4 hours in seconds
MITMDUMP = Path.home() / ".local" / "bin" / "mitmdump"


@dataclass
class HyattHotel:
    property_id: str
    name: str
    address: str
    category: int          # 1–8
    distance_miles: float
    cash_rate: float | None
    award_points: int | None
    currency: str          # e.g. "USD", "EUR"
    rating: float | None   # e.g. 4.3


class HyattCaptureError(Exception):
    pass


def _cache_path(location: str, check_in: str, check_out: str) -> Path:
    slug = re.sub(r"[^a-z0-9]", "_", location.lower())
    return CACHE_DIR / f"{slug}_{check_in}_{check_out}.json"


def _parse_hotels(raw_hotels: list[dict], radius_miles: float) -> list[HyattHotel]:
    results = []
    for h in raw_hotels:
        detail = h.get("hotelDetail", {})

        # Skip non-Hyatt partners (no gpCategory)
        if detail.get("gpCategory") is None:
            continue

        # Skip non-bookable hotels
        if h.get("bookabilityStatus") != "BOOKABLE":
            continue

        # Skip hotels beyond radius
        distance = h.get("distance", 0.0)
        if distance > radius_miles:
            continue

        leading_rate = h.get("leadingRate", {})
        rate = leading_rate.get("rate", 0)
        points = leading_rate.get("points", 0)

        rate_f = float(rate) if rate else 0.0
        cash_rate = rate_f if rate_f > 0 else None
        pts_i = int(points) if points else 0
        award_points = pts_i if pts_i > 0 else None

        address1 = detail.get("address1", "")
        city = detail.get("city", "")
        address = ", ".join(part for part in (address1, city) if part)

        hotel_rating_obj = detail.get("hotelRating")
        rating_val = hotel_rating_obj.get("rating") if hotel_rating_obj else None
        rating = float(rating_val) if rating_val is not None else None

        results.append(HyattHotel(
            property_id=h.get("spiritCode", ""),
            name=detail.get("name", ""),
            address=address,
            category=int(detail["gpCategory"]),
            distance_miles=float(distance),
            cash_rate=cash_rate,
            award_points=award_points,
            currency=leading_rate.get("currencyCode", "USD"),
            rating=rating,
        ))
    return results


def _get_network_service() -> str:
    result = subprocess.run(
        ["networksetup", "-listallnetworkservices"],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = result.stdout.splitlines()
    # First line is a header ("An asterisk..." or similar), skip it
    # Also skip lines with '*' (disabled services)
    for line in lines[1:]:
        line = line.strip()
        if line and not line.startswith("*"):
            return line
    raise HyattCaptureError("No active network service found via networksetup.")


def _browser_capture(location: str, check_in: str, check_out: str) -> None:
    addon_script = Path(__file__).parent / "hyatt_capture.py"
    cache_file = _cache_path(location, check_in, check_out)

    service = None
    mitmdump_proc = subprocess.Popen(
        [
            str(MITMDUMP),
            "--listen-port", "8080",
            "-s", str(addon_script),
            "--mode", "regular",
            "--ssl-insecure",
        ]
    )

    try:
        time.sleep(1)

        service = _get_network_service()
        subprocess.run(
            ["networksetup", "-setwebproxy", service, "localhost", "8080"],
            check=True,
        )
        subprocess.run(
            ["networksetup", "-setsecurewebproxy", service, "localhost", "8080"],
            check=True,
        )

        encoded_location = quote(location)
        url = (
            f"https://www.hyatt.com/search/hotels/en-US/{encoded_location}"
            f"?checkinDate={check_in}&checkoutDate={check_out}"
            f"&rooms=1&adults=1&kids=0&rate=Standard&rateFilter=woh&accessibilityCheck=false"
        )

        subprocess.run(["open", "-a", "Google Chrome", url])

        # Poll for cache file up to 60 seconds
        deadline = time.time() + 60
        while time.time() < deadline:
            if cache_file.exists():
                return
            time.sleep(0.5)

        raise HyattCaptureError(
            "Timed out waiting for results. Ensure Chrome opened and loaded hyatt.com."
        )

    finally:
        # Always restore proxy settings and terminate mitmdump
        if service:
            subprocess.run(
                ["networksetup", "-setwebproxystate", service, "off"],
                check=False,
                capture_output=True,
            )
            subprocess.run(
                ["networksetup", "-setsecurewebproxystate", service, "off"],
                check=False,
                capture_output=True,
            )
        mitmdump_proc.terminate()


def search_hotels(
    location: str,
    check_in: str,
    check_out: str,
    radius_miles: float = 15,
) -> list[HyattHotel]:
    """Cache hit -> parse and return. Cache miss -> browser capture -> parse and return."""
    cache_file = CACHE_DIR / _cache_path(location, check_in, check_out).name

    def _load_cache() -> list[HyattHotel] | None:
        if not cache_file.exists():
            return None
        try:
            data = json.loads(cache_file.read_text())
        except (json.JSONDecodeError, OSError):
            return None
        if time.time() - data.get("timestamp", 0) >= CACHE_TTL:
            return None
        return _parse_hotels(data.get("hotels", []), radius_miles)

    cached = _load_cache()
    if cached is not None:
        return cached

    _browser_capture(location, check_in, check_out)

    try:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise HyattCaptureError(f"Failed to read capture results: {e}") from e
    return _parse_hotels(data.get("hotels", []), radius_miles)
