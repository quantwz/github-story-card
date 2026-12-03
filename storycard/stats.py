"""Statistics computation for GitHub contribution data."""

from collections import Counter
from datetime import datetime
from typing import Any


WEEKDAY_NAMES = [
    "Sundays",
    "Mondays",
    "Tuesdays",
    "Wednesdays",
    "Thursdays",
    "Fridays",
    "Saturdays",
]

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def compute_longest_streak(contribution_days: list[dict]) -> int:
    """
    Compute the longest consecutive day streak with contributions.
    
    Args:
        contribution_days: List of dicts with 'date' and 'count' keys
        
    Returns:
        Length of the longest streak in days
    """
    if not contribution_days:
        return 0

    sorted_days = sorted(contribution_days, key=lambda x: x["date"])

    longest_streak = 0
    current_streak = 0

    for day in sorted_days:
        if day["count"] > 0:
            current_streak += 1
            longest_streak = max(longest_streak, current_streak)
        else:
            current_streak = 0

    return longest_streak


def compute_best_day(contribution_days: list[dict]) -> str:
    """
    Compute the weekday with most contributions.
    
    Args:
        contribution_days: List of dicts with 'weekday' and 'count' keys
        
    Returns:
        Name of the best weekday (e.g., "Mondays")
    """
    if not contribution_days:
        return "Mondays"

    weekday_totals = Counter()

    for day in contribution_days:
        weekday_totals[day["weekday"]] += day["count"]

    if not weekday_totals:
        return "Mondays"

    best_weekday = max(weekday_totals.keys(), key=lambda x: weekday_totals[x])
    return WEEKDAY_NAMES[best_weekday]


def compute_best_month(contribution_days: list[dict]) -> str:
    """
    Compute the month with most contributions.
    
    Args:
        contribution_days: List of dicts with 'date' and 'count' keys
        
    Returns:
        Name of the best month (e.g., "March")
    """
    if not contribution_days:
        return "January"

    month_totals = Counter()

    for day in contribution_days:
        date = datetime.strptime(day["date"], "%Y-%m-%d")
        month_totals[date.month] += day["count"]

    if not month_totals:
        return "January"

    best_month = max(month_totals.keys(), key=lambda x: month_totals[x])
    return MONTH_NAMES[best_month - 1]


def compute_top_languages(language_bytes: dict[str, int], top_n: int = 3) -> list[str]:
    """
    Get the top N languages by bytes of code.
    
    Args:
        language_bytes: Dict mapping language name to byte count
        top_n: Number of top languages to return
        
    Returns:
        List of language names, most used first
    """
    if not language_bytes:
        return []

    sorted_langs = sorted(
        language_bytes.items(), key=lambda x: x[1], reverse=True
    )
    return [lang for lang, _ in sorted_langs[:top_n]]


def compute_percentile(total_commits: int) -> int:
    """
    Estimate the user's percentile ranking based on commits.
    
    This is a rough estimate based on typical GitHub activity distributions.
    
    Args:
        total_commits: Total number of commits in the year
        
    Returns:
        Estimated percentile (1-100, where 1 is top 1%)
    """
    if total_commits >= 2000:
        return 1
    elif total_commits >= 1000:
        return 5
    elif total_commits >= 500:
        return 10
    elif total_commits >= 200:
        return 20
    elif total_commits >= 100:
        return 30
    elif total_commits >= 50:
        return 50
    elif total_commits >= 20:
        return 70
    elif total_commits >= 5:
        return 85
    else:
        return 95


def compute_contribution_grid(contribution_days: list[dict]) -> list[list[int]]:
    """
    Create a contribution grid for visualization (52 weeks x 7 days).
    
    Args:
        contribution_days: List of dicts with 'date' and 'count' keys
        
    Returns:
        2D list of contribution levels (0-4) for each day
    """
    date_to_count = {day["date"]: day["count"] for day in contribution_days}

    if not date_to_count:
        return [[0] * 7 for _ in range(52)]

    max_count = max(date_to_count.values()) if date_to_count else 1
    max_count = max(max_count, 1)

    def level(count: int) -> int:
        if count == 0:
            return 0
        ratio = count / max_count
        if ratio <= 0.25:
            return 1
        elif ratio <= 0.5:
            return 2
        elif ratio <= 0.75:
            return 3
        else:
            return 4

    sorted_days = sorted(contribution_days, key=lambda x: x["date"])

    grid = []
    week = []

    for day in sorted_days:
        week.append(level(day["count"]))
        if len(week) == 7:
            grid.append(week)
            week = []

    if week:
        while len(week) < 7:
            week.append(0)
        grid.append(week)

    while len(grid) < 52:
        grid.append([0] * 7)

    return grid[:52]


def compute_stats(raw_data: dict[str, Any], show_repos: bool = False) -> dict[str, Any]:
    """
    Compute all statistics from raw GitHub data.
    
    Args:
        raw_data: Raw data from GitHubAPI or demo data
        show_repos: Whether to include public repo names (privacy-sensitive)
        
    Returns:
        Dict with all computed stats ready for rendering
    """
    contribution_days = raw_data.get("contribution_days", [])
    language_bytes = raw_data.get("language_bytes", {})
    total_commits = raw_data.get("total_commits", 0)

    stats = {
        "username": raw_data.get("username", "unknown"),
        "avatar_url": raw_data.get("avatar_url"),
        "year": raw_data.get("year", 2026),
        "total_commits": total_commits,
        "total_contributions": raw_data.get("total_contributions", total_commits),
        "longest_streak": compute_longest_streak(contribution_days),
        "best_day": compute_best_day(contribution_days),
        "best_month": compute_best_month(contribution_days),
        "top_languages": compute_top_languages(language_bytes),
        "percentile": compute_percentile(total_commits),
        "stars_earned": raw_data.get("stars_this_year", 0),
        "total_stars": raw_data.get("total_stars", 0),
        "contribution_grid": compute_contribution_grid(contribution_days),
        "issues": raw_data.get("issues", 0),
        "pull_requests": raw_data.get("pull_requests", 0),
        "reviews": raw_data.get("reviews", 0),
    }

    if show_repos:
        stats["top_repos"] = raw_data.get("top_public_repos", [])

    return stats
