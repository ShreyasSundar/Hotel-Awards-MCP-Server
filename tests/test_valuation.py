from datetime import date
from unittest.mock import patch
import pytest
from hyatt_client import HyattHotel
from valuation import (
    HotelOption,
    evaluate_options,
    evaluate_matrix,
    format_response,
    format_matrix,
    _cash_fallback_score,
    CPP_THRESHOLD,
    MIN_CPP_THRESHOLD,
)


def _hotel(
    property_id="H1",
    name="Hyatt Test",
    category=5,
    cash_rate=340.0,
    award_points=17000,
    currency="USD",
    rating=4.3,
    distance_miles=2.0,
):
    return HyattHotel(
        property_id=property_id,
        name=name,
        address="123 Main St, Austin",
        category=category,
        distance_miles=distance_miles,
        cash_rate=cash_rate,
        award_points=award_points,
        currency=currency,
        rating=rating,
    )


class TestEvaluateOptions:
    def test_cpp_calculation(self):
        """CPP = (cash_rate / award_points) * 100."""
        h = _hotel(cash_rate=340.0, award_points=17000)
        options = evaluate_options([h], "2026-05-01", "2026-05-03")
        assert len(options) == 1
        o = options[0]
        assert abs(o.cpp - 2.0) < 0.01
        assert o.nights == 2
        assert o.total_cash == 680.0
        assert o.total_points == 34000

    def test_book_with_points_at_threshold(self):
        """≥ 2.0 CPP → 'Book with points'."""
        h = _hotel(cash_rate=360.0, award_points=17000)  # 2.12 CPP
        options = evaluate_options([h], "2026-05-01", "2026-05-03")
        assert options[0].recommendation == "Book with points"

    def test_pay_cash_below_threshold(self):
        """< 2.0 CPP → 'Pay cash'."""
        h = _hotel(cash_rate=200.0, award_points=17000)  # 1.18 CPP
        options = evaluate_options([h], "2026-05-01", "2026-05-03")
        assert options[0].recommendation == "Pay cash"

    def test_no_cash_rate(self):
        """Hotel with no cash rate → CPP None, 'Check Hyatt.com'."""
        h = _hotel(cash_rate=None, award_points=17000)
        options = evaluate_options([h], "2026-05-01", "2026-05-03")
        assert options[0].cpp is None
        assert options[0].recommendation == "Check Hyatt.com"

    def test_fallback_points_used_when_no_live_points(self):
        """If award_points is None, fallback chart is used."""
        h = _hotel(cash_rate=340.0, award_points=None, category=5)
        # Category 5, before May 2026 → standard = 17000
        options = evaluate_options([h], "2026-04-10", "2026-04-12")
        assert options[0].points_source in ("fallback_standard", "fallback_range")
        assert options[0].cpp is not None

    def test_fallback_range_for_may_2026(self):
        """May 2026+ with no live points → tuple CPP."""
        h = _hotel(cash_rate=340.0, award_points=None, category=5)
        options = evaluate_options([h], "2026-05-10", "2026-05-12")
        assert options[0].points_source == "fallback_range"
        assert isinstance(options[0].cpp, tuple)

    def test_sorted_by_cpp_descending(self):
        """Options sorted by CPP descending; None CPP last."""
        h1 = _hotel("H1", cash_rate=400.0, award_points=17000)   # 2.35 CPP
        h2 = _hotel("H2", cash_rate=200.0, award_points=17000)   # 1.18 CPP
        h3 = _hotel("H3", cash_rate=None, award_points=17000)    # no CPP
        options = evaluate_options([h2, h3, h1], "2026-05-01", "2026-05-03")
        assert options[0].hotel.property_id == "H1"
        assert options[1].hotel.property_id == "H2"
        assert options[2].hotel.property_id == "H3"


class TestEvaluateMatrix:
    def test_calls_evaluate_per_window(self):
        h = _hotel()
        windows = {
            ("2026-05-01", "2026-05-03"): [h],
            ("2026-05-08", "2026-05-10"): [h],
        }
        matrix = evaluate_matrix(windows)
        assert len(matrix) == 2
        assert all(isinstance(v, list) for v in matrix.values())


class TestCashFallback:
    def test_cash_fallback_when_no_cpp_above_min(self):
        """format_response includes cash fallback section when all CPP < 1.0."""
        h1 = _hotel("H1", cash_rate=100.0, award_points=17000, rating=4.5)  # 0.59 CPP
        h2 = _hotel("H2", cash_rate=80.0, award_points=17000, rating=3.5)   # 0.47 CPP
        result = format_response(
            evaluate_options([h1, h2], "2026-05-01", "2026-05-03"), "Austin, TX"
        )
        assert "No award options" in result or "cash value" in result.lower()

    def test_cash_fallback_prefers_higher_rated(self):
        """Cash fallback scoring: rating ≥ 4.0 gets 1.2x bonus."""
        h_rated = _hotel(cash_rate=100.0, rating=4.3)
        h_unrated = _hotel(cash_rate=100.0, rating=3.5)
        assert _cash_fallback_score(h_rated) > _cash_fallback_score(h_unrated)

    def test_cash_fallback_prefers_cheaper(self):
        """Lower cash rate → higher fallback score."""
        cheap = _hotel(cash_rate=80.0, rating=4.0)
        expensive = _hotel(cash_rate=200.0, rating=4.0)
        assert _cash_fallback_score(cheap) > _cash_fallback_score(expensive)


class TestFormatMatrix:
    def test_format_matrix_output(self):
        h1 = _hotel("H1", "Hyatt Regency Austin", category=5, cash_rate=340.0, award_points=17000)
        h2 = _hotel("H2", "Hyatt Place Austin", category=3, cash_rate=150.0, award_points=9000)
        windows = {
            ("2026-05-01", "2026-05-03"): [h1, h2],
            ("2026-05-08", "2026-05-10"): [h1, h2],
        }
        matrix = evaluate_matrix(windows)
        output = format_matrix(matrix, "Austin, TX")
        assert "Hyatt Regency Austin" in output
        assert "Hyatt Place Austin" in output
        assert "May" in output
        assert "Recommendation" in output

    def test_format_matrix_dash_for_empty_window(self):
        """Windows with no hotels show — in matrix."""
        h = _hotel()
        windows = {
            ("2026-05-01", "2026-05-03"): [h],
            ("2026-05-08", "2026-05-10"): [],
        }
        matrix = evaluate_matrix(windows)
        output = format_matrix(matrix, "Austin, TX")
        assert "—" in output
