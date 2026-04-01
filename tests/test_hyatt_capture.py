import json
import time
from pathlib import Path
from unittest.mock import MagicMock
import pytest
from hyatt_capture import HyattCapture, extract_hotel_data, _parse_rsc_payload


FIXTURE = Path(__file__).parent / "fixtures" / "raw_body.html"


class TestExtractHotelData:
    def test_extracts_hotels_from_fixture(self):
        """extract_hotel_data parses raw_body.html and returns hotel list."""
        html = FIXTURE.read_text(encoding="utf-8")
        result = extract_hotel_data(html)
        assert result is not None
        hotels = result["hotels"]
        assert len(hotels) > 0
        for h in hotels:
            assert "spiritCode" in h

    def test_returns_none_if_no_hotel_data(self):
        """Returns None if RSC payload contains no hotelData."""
        result = extract_hotel_data("<html>no data here</html>")
        assert result is None

    def test_center_point_present(self):
        """extract_hotel_data also returns centerPoint from the payload."""
        html = FIXTURE.read_text(encoding="utf-8")
        result = extract_hotel_data(html)
        assert result is not None
        assert "center" in result


class TestParseRscPayload:
    def test_unescapes_json_string(self):
        """_parse_rsc_payload correctly unescapes a double-encoded JSON string."""
        inner = json.dumps({
            "hotelData": {
                "hotelSummaries": [{"spiritCode": "TEST"}],
                "centerPoint": {}
            }
        })
        escaped = inner.replace('"', '\\"')
        payload = f'self.__next_f.push([1,"{escaped}"])'
        result = _parse_rsc_payload(payload)
        assert result is not None
        assert result["hotels"][0]["spiritCode"] == "TEST"

    def test_returns_none_for_unrelated_payload(self):
        result = _parse_rsc_payload('self.__next_f.push([1,"{\\"other\\":\\"data\\"}"])')
        assert result is None


class TestHyattCaptureAddon:
    def test_writes_cache_file_on_matching_response(self, tmp_path):
        """HyattCapture writes cache file when response matches hyatt search URL."""
        html = FIXTURE.read_text(encoding="utf-8")
        addon = HyattCapture(cache_dir=tmp_path)

        flow = MagicMock()
        flow.request.url = (
            "https://www.hyatt.com/search/hotels/en-US/Austin%2C%20TX"
            "?checkinDate=2026-05-01&checkoutDate=2026-05-03"
        )
        flow.response.content = html.encode("utf-8")
        flow.response.headers = {"content-type": "text/html"}

        addon.response(flow)

        cache_files = list(tmp_path.glob("*.json"))
        assert len(cache_files) == 1
        data = json.loads(cache_files[0].read_text())
        assert "hotels" in data
        assert "timestamp" in data

    def test_ignores_non_search_responses(self, tmp_path):
        """HyattCapture ignores responses not matching the search URL pattern."""
        addon = HyattCapture(cache_dir=tmp_path)

        flow = MagicMock()
        flow.request.url = "https://www.hyatt.com/en-US/hotel/some-hotel"
        flow.response.content = b"<html></html>"
        flow.response.headers = {"content-type": "text/html"}

        addon.response(flow)

        assert list(tmp_path.glob("*.json")) == []

    def test_cache_filename_from_url_params(self, tmp_path):
        """Cache filename encodes location slug + dates from URL."""
        html = FIXTURE.read_text(encoding="utf-8")
        addon = HyattCapture(cache_dir=tmp_path)

        flow = MagicMock()
        flow.request.url = (
            "https://www.hyatt.com/search/hotels/en-US/Austin%2C%20TX"
            "?checkinDate=2026-05-01&checkoutDate=2026-05-03"
        )
        flow.response.content = html.encode("utf-8")
        flow.response.headers = {"content-type": "text/html"}

        addon.response(flow)

        files = list(tmp_path.glob("*.json"))
        assert len(files) == 1
        assert "2026-05-01" in files[0].name
        assert "2026-05-03" in files[0].name
