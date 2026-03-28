import httpx

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "hyatt-mcp/0.1 (personal travel optimizer)"


def geocode(location: str) -> tuple[float, float]:
    """Returns (lat, lng). Raises ValueError if location not found."""
    response = httpx.get(
        NOMINATIM_SEARCH_URL,
        params={"q": location, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=10.0,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError(f"Could not geocode location: {location}")
    return float(results[0]["lat"]), float(results[0]["lon"])
