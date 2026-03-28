from datetime import date
import pytest
from award_chart import get_fallback_points


class TestGetFallbackPoints:
    def test_before_may_2026_returns_standard_int(self):
        result = get_fallback_points(category=3, check_in=date(2026, 4, 30))
        assert result == 9000

    def test_category_1_before_may_2026(self):
        result = get_fallback_points(category=1, check_in=date(2025, 6, 1))
        assert result == 3500

    def test_category_8_before_may_2026(self):
        result = get_fallback_points(category=8, check_in=date(2026, 1, 1))
        assert result == 40000

    def test_may_2026_returns_tuple(self):
        result = get_fallback_points(category=3, check_in=date(2026, 5, 1))
        assert isinstance(result, tuple)
        assert result == (8000, 20000)

    def test_after_may_2026_returns_tuple(self):
        result = get_fallback_points(category=5, check_in=date(2027, 1, 1))
        assert isinstance(result, tuple)
        assert result == (15000, 35000)

    def test_category_8_after_may_2026(self):
        result = get_fallback_points(category=8, check_in=date(2026, 6, 1))
        assert result == (35000, 75000)

    def test_invalid_category_raises_value_error(self):
        with pytest.raises(ValueError, match="Unknown Hyatt category"):
            get_fallback_points(category=0, check_in=date(2026, 4, 1))
