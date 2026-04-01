import pytest
from datetime import date, timedelta
from unittest.mock import patch
from date_resolver import resolve_date_windows


# Pin "today" to a fixed date so tests are deterministic
TODAY = date(2026, 4, 1)


def _mock_today():
    return TODAY


@patch("date_resolver._today", side_effect=_mock_today)
class TestWeekends:
    def test_weekend_in_may(self, _mock):
        """'a weekend in May' → all Fri-Sun pairs in May 2026, future only."""
        windows = resolve_date_windows("a weekend in May", nights=None)
        # All of May 2026 is future from April 1
        # May Fridays: 1, 8, 15, 22, 29
        assert len(windows) == 5
        for check_in, check_out in windows:
            d = date.fromisoformat(check_in)
            assert d.weekday() == 4  # Friday
            assert (date.fromisoformat(check_out) - d).days == 2

    def test_weekends_in_may_plural(self, _mock):
        """'weekends in May' same as 'a weekend in May'."""
        assert resolve_date_windows("weekends in May", None) == \
               resolve_date_windows("a weekend in May", None)

    def test_weekend_past_windows_skipped(self, _mock):
        """Past-month queries return windows from next year, all future."""
        windows = resolve_date_windows("a weekend in March", None)
        # March 2026 is past — should return March 2027
        assert len(windows) > 0
        for check_in, _ in windows:
            assert date.fromisoformat(check_in) >= TODAY

    def test_weekend_max_8(self, _mock):
        """Result capped at 8 windows."""
        # Use a month with many weekends, but cap is 8
        windows = resolve_date_windows("a weekend in January", None)
        assert len(windows) <= 8


@patch("date_resolver._today", side_effect=_mock_today)
class TestEarlyMidLate:
    def test_early_june_requires_nights(self, _mock):
        with pytest.raises(ValueError, match="nights required"):
            resolve_date_windows("early June", nights=None)

    def test_early_june_3_nights(self, _mock):
        """'early June' with nights=3 → Mon-start windows in days 1-10."""
        windows = resolve_date_windows("early June", nights=3)
        # June 1-10: Mondays are June 1, June 8
        assert len(windows) == 2
        check_in, check_out = windows[0]
        d = date.fromisoformat(check_in)
        assert d == date(2026, 6, 1)
        assert date.fromisoformat(check_out) == date(2026, 6, 4)

    def test_mid_july_2_nights(self, _mock):
        """'mid July' with nights=2 → Mon-start windows in days 11-20."""
        windows = resolve_date_windows("mid July", nights=2)
        # July 11-20: Mondays are July 13, July 20
        assert len(windows) == 2
        assert date.fromisoformat(windows[0][0]) == date(2026, 7, 13)

    def test_late_august_5_nights(self, _mock):
        """'late August' with nights=5 → Mon-start windows in days 21-end."""
        windows = resolve_date_windows("late August", nights=5)
        # Aug 21-31: Mondays are Aug 24, Aug 31
        assert len(windows) == 2
        d = date.fromisoformat(windows[0][0])
        assert d == date(2026, 8, 24)
        assert date.fromisoformat(windows[0][1]) == date(2026, 8, 29)

    def test_past_windows_skipped(self, _mock):
        """Windows before today are skipped even in early/mid/late."""
        # early April from April 1: April 6 is the first Monday in days 1-10
        windows = resolve_date_windows("early April", nights=2)
        for ci, _ in windows:
            assert date.fromisoformat(ci) >= TODAY


@patch("date_resolver._today", side_effect=_mock_today)
class TestNDays:
    def test_3_nights_in_june(self, _mock):
        """'3 nights in June' → weekly Mon-start 3-night windows across full June."""
        windows = resolve_date_windows("3 nights in June", nights=None)
        # June Mondays: 1, 8, 15, 22, 29 → 5 windows
        assert len(windows) == 5
        for ci, co in windows:
            assert (date.fromisoformat(co) - date.fromisoformat(ci)).days == 3

    def test_6_days_in_july(self, _mock):
        """'6 days in July' → weekly 6-night Mon-start windows."""
        windows = resolve_date_windows("6 days in July", nights=None)
        for ci, co in windows:
            assert (date.fromisoformat(co) - date.fromisoformat(ci)).days == 6

    def test_n_days_max_8(self, _mock):
        windows = resolve_date_windows("2 nights in June", None)
        assert len(windows) <= 8


@patch("date_resolver._today", side_effect=_mock_today)
class TestMonthAlone:
    def test_month_alone_requires_nights(self, _mock):
        with pytest.raises(ValueError, match="nights required"):
            resolve_date_windows("June", nights=None)

    def test_month_alone_with_nights(self, _mock):
        """'June' with nights=2 → weekly Mon-start windows across full June."""
        windows = resolve_date_windows("June", nights=2)
        assert len(windows) > 0
        for ci, co in windows:
            assert (date.fromisoformat(co) - date.fromisoformat(ci)).days == 2


@patch("date_resolver._today", side_effect=_mock_today)
class TestErrors:
    def test_unrecognized_query(self, _mock):
        with pytest.raises(ValueError, match="Unrecognized date query"):
            resolve_date_windows("next Tuesday", None)

    def test_all_past(self, _mock):
        """Past month → uses next year, returns future windows."""
        windows = resolve_date_windows("a weekend in January", None)
        # January 2026 is past from April 1 — should return January 2027
        assert len(windows) > 0
        for check_in, _ in windows:
            d = date.fromisoformat(check_in)
            assert d.year == 2027
