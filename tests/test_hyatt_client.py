import json
import time
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
from hyatt_client import (
    HyattHotel,
    HyattCaptureError,
    search_hotels,
    _parse_hotels,
    _cache_path,
)


HOTEL_RAW = {
    "spiritCode": "AUSTX",
    "bookabilityStatus": "BOOKABLE",
    "distance": 1.2,
    "hotelDetail": {
        "name": "Hyatt Regency Austin",
        "address1": "208 Barton Springs Rd",
        "city": "Austin",
        "gpCategory": "5",
        "hotelRating": {"rating": 4.3},
    },
    "leadingRate": {
        "rate": 289.0,
        "points": 17000,
        "currencyCode": "USD",
    },
}

HOTEL_NO_CATEGORY = {
    **HOTEL_RAW,
    "spiritCode": "PARTNER",
    "hotelDetail": {**HOTEL_RAW["hotelDetail"], "gpCategory": None},
}

HOTEL_NOT_BOOKABLE = {
    **HOTEL_RAW,
    "spiritCode": "CLOSED",
    "bookabilityStatus": "NOT_AVAILABLE",
}

HOTEL_ZERO_RATE = {
    **HOTEL_RAW,
    "spiritCode": "FREEPT",
    "leadingRate": {"rate": 0, "points": 0, "currencyCode": "USD"},
}

HOTEL_NO_RATING = {
    **HOTEL_RAW,
    "spiritCode": "NORAT",
    "hotelDetail": {
        "name": "Hyatt Place Austin",
        "address1": "123 Main St",
        "city": "Austin",
        "gpCategory": "3",
    },
    "leadingRate": {"rate": 150.0, "points": 9000, "currencyCode": "USD"},
}


class TestParseHotels:
    def test_parses_valid_hotel(self):
        hotels = _parse_hotels([HOTEL_RAW], radius_miles=15)
        assert len(hotels) == 1
        h = hotels[0]
        assert h.property_id == "AUSTX"
        assert h.name == "Hyatt Regency Austin"
        assert h.category == 5
        assert h.distance_miles == 1.2
        assert h.cash_rate == 289.0
        assert h.award_points == 17000
        assert h.currency == "USD"
        assert h.rating == 4.3

    def test_skips_missing_category(self):
        hotels = _parse_hotels([HOTEL_NO_CATEGORY], radius_miles=15)
        assert hotels == []

    def test_skips_not_bookable(self):
        hotels = _parse_hotels([HOTEL_NOT_BOOKABLE], radius_miles=15)
        assert hotels == []

    def test_zero_rate_becomes_none(self):
        hotels = _parse_hotels([HOTEL_ZERO_RATE], radius_miles=15)
        assert len(hotels) == 1
        assert hotels[0].cash_rate is None
        assert hotels[0].award_points is None

    def test_missing_rating_becomes_none(self):
        hotels = _parse_hotels([HOTEL_NO_RATING], radius_miles=15)
        assert len(hotels) == 1
        assert hotels[0].rating is None

    def test_filters_by_radius(self):
        far = {**HOTEL_RAW, "spiritCode": "FAR", "distance": 20.0}
        hotels = _parse_hotels([HOTEL_RAW, far], radius_miles=15)
        assert len(hotels) == 1
        assert hotels[0].property_id == "AUSTX"


class TestCachePath:
    def test_slugifies_location(self):
        p = _cache_path("Austin, TX", "2026-05-01", "2026-05-03")
        assert "austin__tx" in p.name
        assert "2026-05-01" in p.name
        assert "2026-05-03" in p.name


class TestSearchHotelsCache:
    def test_returns_from_fresh_cache(self, tmp_path):
        """Returns cached hotels without launching Chrome."""
        cache_data = {
            "timestamp": time.time(),
            "hotels": [HOTEL_RAW],
            "center": {},
        }
        cache_file = tmp_path / "austin__tx_2026-05-01_2026-05-03.json"
        cache_file.write_text(json.dumps(cache_data))

        with patch("hyatt_client.CACHE_DIR", tmp_path):
            hotels = search_hotels("Austin, TX", "2026-05-01", "2026-05-03")

        assert len(hotels) == 1
        assert hotels[0].property_id == "AUSTX"

    def test_stale_cache_triggers_capture(self, tmp_path):
        """Cache older than 4 hours triggers browser capture."""
        stale_time = time.time() - (4 * 3600 + 1)
        cache_data = {"timestamp": stale_time, "hotels": [HOTEL_RAW], "center": {}}
        cache_file = tmp_path / "austin__tx_2026-05-01_2026-05-03.json"
        cache_file.write_text(json.dumps(cache_data))

        fresh_data = {"timestamp": time.time(), "hotels": [HOTEL_RAW], "center": {}}

        with patch("hyatt_client.CACHE_DIR", tmp_path), \
             patch("hyatt_client._browser_capture") as mock_capture:
            mock_capture.side_effect = lambda *_: cache_file.write_text(
                json.dumps(fresh_data)
            )
            hotels = search_hotels("Austin, TX", "2026-05-01", "2026-05-03")

        mock_capture.assert_called_once()
        assert len(hotels) == 1

    def test_missing_cache_triggers_capture(self, tmp_path):
        """No cache file triggers browser capture."""
        fresh_data = {
            "timestamp": time.time(),
            "hotels": [HOTEL_RAW],
            "center": {},
        }
        cache_file = tmp_path / "austin__tx_2026-05-01_2026-05-03.json"

        with patch("hyatt_client.CACHE_DIR", tmp_path), \
             patch("hyatt_client._browser_capture") as mock_capture:
            mock_capture.side_effect = lambda *_: cache_file.write_text(
                json.dumps(fresh_data)
            )
            hotels = search_hotels("Austin, TX", "2026-05-01", "2026-05-03")

        mock_capture.assert_called_once()
        assert len(hotels) == 1
