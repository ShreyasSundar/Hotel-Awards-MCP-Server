import pytest
import respx
import httpx
from geocoder import geocode

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class TestGeocode:
    @respx.mock
    def test_successful_geocode(self):
        respx.get(NOMINATIM_URL).mock(
            return_value=httpx.Response(
                200,
                json=[{"lat": "41.8781", "lon": "-87.6298"}],
            )
        )
        lat, lng = geocode("Chicago, IL")
        assert abs(lat - 41.8781) < 0.0001
        assert abs(lng - (-87.6298)) < 0.0001

    @respx.mock
    def test_not_found_raises_value_error(self):
        respx.get(NOMINATIM_URL).mock(
            return_value=httpx.Response(200, json=[])
        )
        with pytest.raises(ValueError, match="Could not geocode location: Nowhere"):
            geocode("Nowhere")

    @respx.mock
    def test_user_agent_header_is_set(self):
        request_headers = {}

        def capture(request):
            request_headers.update(dict(request.headers))
            return httpx.Response(200, json=[{"lat": "0.0", "lon": "0.0"}])

        respx.get(NOMINATIM_URL).mock(side_effect=capture)
        geocode("Test City")
        assert "user-agent" in request_headers
        assert request_headers["user-agent"] != ""
