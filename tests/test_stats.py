"""Tests for statistics computation functions."""

import pytest
from storycard.stats import (
    compute_longest_streak,
    compute_best_day,
    compute_best_month,
    compute_top_languages,
    compute_percentile,
    compute_contribution_grid,
    compute_stats,
)


class TestComputeLongestStreak:
    """Tests for compute_longest_streak function."""

    def test_empty_days(self):
        assert compute_longest_streak([]) == 0

    def test_all_zeros(self):
        days = [{"date": f"2026-01-{i:02d}", "count": 0} for i in range(1, 8)]
        assert compute_longest_streak(days) == 0

    def test_single_day(self):
        days = [{"date": "2026-01-01", "count": 5}]
        assert compute_longest_streak(days) == 1

    def test_consecutive_streak(self):
        days = [
            {"date": "2026-01-01", "count": 1},
            {"date": "2026-01-02", "count": 2},
            {"date": "2026-01-03", "count": 3},
            {"date": "2026-01-04", "count": 0},
            {"date": "2026-01-05", "count": 1},
        ]
        assert compute_longest_streak(days) == 3

    def test_multiple_streaks_returns_longest(self):
        days = [
            {"date": "2026-01-01", "count": 1},
            {"date": "2026-01-02", "count": 1},
            {"date": "2026-01-03", "count": 0},
            {"date": "2026-01-04", "count": 1},
            {"date": "2026-01-05", "count": 1},
            {"date": "2026-01-06", "count": 1},
            {"date": "2026-01-07", "count": 1},
            {"date": "2026-01-08", "count": 0},
        ]
        assert compute_longest_streak(days) == 4

    def test_unsorted_input(self):
        days = [
            {"date": "2026-01-03", "count": 1},
            {"date": "2026-01-01", "count": 1},
            {"date": "2026-01-02", "count": 1},
        ]
        assert compute_longest_streak(days) == 3


class TestComputeBestDay:
    """Tests for compute_best_day function."""

    def test_empty_days(self):
        assert compute_best_day([]) == "Mondays"

    def test_single_weekday(self):
        days = [
            {"weekday": 1, "count": 10},
        ]
        assert compute_best_day(days) == "Mondays"

    def test_multiple_weekdays(self):
        days = [
            {"weekday": 0, "count": 5},
            {"weekday": 1, "count": 15},
            {"weekday": 2, "count": 10},
        ]
        assert compute_best_day(days) == "Mondays"

    def test_aggregates_same_weekday(self):
        days = [
            {"weekday": 5, "count": 3},
            {"weekday": 5, "count": 7},
            {"weekday": 1, "count": 5},
        ]
        assert compute_best_day(days) == "Fridays"

    def test_all_weekdays(self):
        days = [
            {"weekday": 0, "count": 1},
            {"weekday": 1, "count": 2},
            {"weekday": 2, "count": 3},
            {"weekday": 3, "count": 4},
            {"weekday": 4, "count": 5},
            {"weekday": 5, "count": 6},
            {"weekday": 6, "count": 7},
        ]
        assert compute_best_day(days) == "Saturdays"


class TestComputeBestMonth:
    """Tests for compute_best_month function."""

    def test_empty_days(self):
        assert compute_best_month([]) == "January"

    def test_single_month(self):
        days = [{"date": "2026-03-15", "count": 10}]
        assert compute_best_month(days) == "March"

    def test_multiple_months(self):
        days = [
            {"date": "2026-01-15", "count": 5},
            {"date": "2026-03-15", "count": 20},
            {"date": "2026-06-15", "count": 10},
        ]
        assert compute_best_month(days) == "March"

    def test_aggregates_same_month(self):
        days = [
            {"date": "2026-07-01", "count": 3},
            {"date": "2026-07-15", "count": 7},
            {"date": "2026-07-30", "count": 5},
            {"date": "2026-01-15", "count": 10},
        ]
        assert compute_best_month(days) == "July"

    def test_december(self):
        days = [{"date": "2026-12-25", "count": 100}]
        assert compute_best_month(days) == "December"


class TestComputeTopLanguages:
    """Tests for compute_top_languages function."""

    def test_empty_dict(self):
        assert compute_top_languages({}) == []

    def test_single_language(self):
        assert compute_top_languages({"Python": 1000}) == ["Python"]

    def test_top_3_default(self):
        languages = {
            "Python": 500,
            "JavaScript": 400,
            "Go": 300,
            "Rust": 200,
            "Ruby": 100,
        }
        result = compute_top_languages(languages)
        assert result == ["Python", "JavaScript", "Go"]

    def test_custom_top_n(self):
        languages = {
            "Python": 500,
            "JavaScript": 400,
            "Go": 300,
        }
        result = compute_top_languages(languages, top_n=2)
        assert result == ["Python", "JavaScript"]

    def test_fewer_than_n_languages(self):
        languages = {"Python": 500, "Go": 300}
        result = compute_top_languages(languages, top_n=5)
        assert result == ["Python", "Go"]


class TestComputePercentile:
    """Tests for compute_percentile function."""

    def test_zero_commits(self):
        assert compute_percentile(0) == 95

    def test_few_commits(self):
        assert compute_percentile(5) == 85

    def test_moderate_commits(self):
        assert compute_percentile(100) == 30

    def test_high_commits(self):
        assert compute_percentile(500) == 10

    def test_very_high_commits(self):
        assert compute_percentile(1000) == 5

    def test_exceptional_commits(self):
        assert compute_percentile(2000) == 1


class TestComputeContributionGrid:
    """Tests for compute_contribution_grid function."""

    def test_empty_days(self):
        grid = compute_contribution_grid([])
        assert len(grid) == 52
        assert all(len(week) == 7 for week in grid)
        assert all(all(level == 0 for level in week) for week in grid)

    def test_single_contribution(self):
        days = [{"date": "2026-01-01", "count": 5}]
        grid = compute_contribution_grid(days)
        assert grid[0][0] == 4

    def test_varying_levels(self):
        days = [
            {"date": "2026-01-01", "count": 0},
            {"date": "2026-01-02", "count": 1},
            {"date": "2026-01-03", "count": 5},
            {"date": "2026-01-04", "count": 10},
            {"date": "2026-01-05", "count": 15},
            {"date": "2026-01-06", "count": 20},
            {"date": "2026-01-07", "count": 20},
        ]
        grid = compute_contribution_grid(days)
        assert grid[0][0] == 0
        assert grid[0][1] >= 1
        assert grid[0][6] == 4


class TestComputeStats:
    """Tests for compute_stats function."""

    def test_basic_stats(self):
        raw_data = {
            "username": "testuser",
            "avatar_url": "https://example.com/avatar.png",
            "year": 2026,
            "total_commits": 100,
            "total_contributions": 150,
            "contribution_days": [
                {"date": "2026-03-01", "count": 5, "weekday": 1},
                {"date": "2026-03-02", "count": 3, "weekday": 2},
            ],
            "language_bytes": {"Python": 1000, "Go": 500},
            "stars_this_year": 10,
            "total_stars": 50,
        }

        stats = compute_stats(raw_data)

        assert stats["username"] == "testuser"
        assert stats["year"] == 2026
        assert stats["total_commits"] == 100
        assert stats["longest_streak"] == 2
        assert stats["best_month"] == "March"
        assert stats["top_languages"] == ["Python", "Go"]
        assert stats["stars_earned"] == 10

    def test_privacy_no_repos_by_default(self):
        raw_data = {
            "username": "testuser",
            "year": 2026,
            "total_commits": 50,
            "contribution_days": [],
            "language_bytes": {},
            "top_public_repos": ["secret-project", "another-repo"],
        }

        stats = compute_stats(raw_data, show_repos=False)
        assert "top_repos" not in stats

    def test_show_repos_flag(self):
        raw_data = {
            "username": "testuser",
            "year": 2026,
            "total_commits": 50,
            "contribution_days": [],
            "language_bytes": {},
            "top_public_repos": ["public-repo-1", "public-repo-2"],
        }

        stats = compute_stats(raw_data, show_repos=True)
        assert stats["top_repos"] == ["public-repo-1", "public-repo-2"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
