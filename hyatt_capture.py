"""
hyatt_capture.py — mitmproxy addon for extracting RSC hotel data from Hyatt search pages.

The Hyatt website is a Next.js App Router application. Hotel search results are embedded
in the HTML as React Server Component (RSC) payloads inside <script> tags:

    <script>self.__next_f.push([1,"...very long escaped JSON string..."])</script>

The RSC wire format uses lines like `N:JSON` where N is a hex/decimal identifier.
The escaped string uses \" for inner quotes.
"""

import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

CACHE_DIR = Path.home() / ".hyatt-mcp" / "cache"

# Matches: self.__next_f.push([1,"ESCAPED_STRING"])
_RSC_PATTERN = re.compile(
    r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)',
    re.DOTALL,
)


def _extract_from_parsed(data) -> dict | None:
    """Recursively search parsed JSON for a dict containing 'hotelData'."""
    if isinstance(data, dict):
        if "hotelData" in data:
            hotel_data = data["hotelData"]
            return {
                "hotels": hotel_data.get("hotelSummaries", []),
                "center": hotel_data.get("centerPoint", {}),
            }
        for v in data.values():
            result = _extract_from_parsed(v)
            if result is not None:
                return result
    elif isinstance(data, list):
        for item in data:
            result = _extract_from_parsed(item)
            if result is not None:
                return result
    return None


def _unescape_rsc(escaped: str) -> str:
    """Unescape an RSC payload string (reverses JSON string encoding)."""
    return (
        escaped
        .replace('\\\\', '\\')
        .replace('\\"', '"')
        .replace('\\n', '\n')
        .replace('\\t', '\t')
    )


def _parse_rsc_payload(payload: str) -> dict | None:
    """
    Given a full `self.__next_f.push([1,"..."])` string, unescape the inner
    string and attempt to extract hotelData from it.

    Returns {"hotels": [...], "center": {...}} or None.
    """
    m = _RSC_PATTERN.match(payload.strip())
    if not m:
        # Also try searching within the payload string
        m = _RSC_PATTERN.search(payload)
    if not m:
        return None

    escaped = m.group(1)
    raw = _unescape_rsc(escaped)

    if "hotelData" not in raw:
        return None

    # RSC wire format: lines start with a hex/decimal id followed by colon.
    # Strip that prefix to get the JSON payload.
    colon_idx = raw.find(":")
    if colon_idx > 0 and re.match(r'^[0-9a-fA-F]+$', raw[:colon_idx]):
        json_part = raw[colon_idx + 1:]
    else:
        json_part = raw

    # Try parsing the full JSON part
    try:
        data = json.loads(json_part)
        result = _extract_from_parsed(data)
        if result is not None:
            return result
    except json.JSONDecodeError:
        pass

    # Fallback: try parsing as plain JSON (no RSC prefix)
    try:
        data = json.loads(raw)
        result = _extract_from_parsed(data)
        if result is not None:
            return result
    except json.JSONDecodeError:
        pass

    # Fallback: bracket-counting to extract the object containing hotelData
    search_target = raw if colon_idx <= 0 else json_part
    idx = search_target.find('"hotelData"')
    if idx != -1:
        start = search_target.rfind('{', 0, idx)
        if start != -1:
            depth = 0
            end = start
            for i, ch in enumerate(search_target[start:], start):
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            try:
                chunk = json.loads(search_target[start:end])
                result = _extract_from_parsed(chunk)
                if result is not None:
                    return result
            except json.JSONDecodeError:
                pass

    return None


def extract_hotel_data(html: str) -> dict | None:
    """
    Scan HTML for all `self.__next_f.push([1,"..."])` script tags.
    For each, unescape and try to parse as JSON.
    If parsed JSON contains `hotelData`, return {"hotels": [...], "center": {...}}.
    Returns None if not found.
    """
    for m in _RSC_PATTERN.finditer(html):
        # Reconstruct the full push call for _parse_rsc_payload
        full_payload = f'self.__next_f.push([1,"{m.group(1)}"])'
        result = _parse_rsc_payload(full_payload)
        if result is not None:
            return result
    return None


class HyattCapture:
    """
    mitmproxy addon that intercepts Hyatt hotel search responses and extracts
    RSC hotel data, writing it to a local cache directory as JSON.
    """

    # URL path pattern for Hyatt hotel search pages
    _SEARCH_PATH_RE = re.compile(r'/search/hotels/en-US/')

    def __init__(self, cache_dir: Path = CACHE_DIR) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def response(self, flow) -> None:
        """Called by mitmproxy for each response. Intercepts Hyatt search pages."""
        url = flow.request.url
        content_type = flow.response.headers.get("content-type", "")

        # Only process Hyatt hotel search URLs with HTML content
        if "hyatt.com" not in url:
            return
        if not self._SEARCH_PATH_RE.search(url):
            return
        if not content_type.startswith("text/html"):
            return

        html = flow.response.content.decode("utf-8", errors="replace")
        hotel_result = extract_hotel_data(html)
        if hotel_result is None:
            return

        # Build cache filename from URL components
        parsed = urlparse(url)
        # Location slug: last path segment, decoded and sanitized
        path_parts = parsed.path.rstrip("/").split("/")
        location_raw = unquote(path_parts[-1]) if path_parts else "unknown"
        location_slug = re.sub(r'[^a-z0-9]', '_', location_raw.lower())

        # Dates from query params
        qs = parse_qs(parsed.query)
        check_in = qs.get("checkinDate", ["unknown"])[0]
        check_out = qs.get("checkoutDate", ["unknown"])[0]

        filename = f"{location_slug}_{check_in}_{check_out}.json"
        cache_path = self.cache_dir / filename

        payload = {
            "timestamp": time.time(),
            "hotels": hotel_result["hotels"],
            "center": hotel_result["center"],
        }
        try:
            cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError:
            pass  # don't crash mitmdump if cache write fails


# mitmproxy entry point
addons = [HyattCapture()]
