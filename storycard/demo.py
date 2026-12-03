"""Demo data for testing without GitHub API access."""

import random
from datetime import datetime, timedelta
from typing import Any


def get_demo_data(username: str, year: int) -> dict[str, Any]:
    """
    Generate realistic demo data for a user.
    
    This creates synthetic data for testing and demonstration purposes.
    Uses deterministic randomness based on username for consistency.
    
    Args:
        username: GitHub username (used for seeding)
        year: Year to generate data for
        
    Returns:
        Dict matching the structure of GitHubAPI.fetch_user_data()
    """
    seed = sum(ord(c) for c in username) + year
    rng = random.Random(seed)
    
    contribution_days = []
    start_date = datetime(year, 1, 1)
    
    total_commits = 0
    for day_offset in range(365):
        date = start_date + timedelta(days=day_offset)
        
        weekday = date.weekday()
        is_weekend = weekday in (5, 6)
        
        if is_weekend:
            prob = 0.3
            max_commits = 5
        else:
            prob = 0.6
            max_commits = 15
        
        if rng.random() < prob:
            commits = rng.randint(1, max_commits)
        else:
            commits = 0
        
        total_commits += commits
        
        contribution_days.append({
            "date": date.strftime("%Y-%m-%d"),
            "count": commits,
            "weekday": (weekday + 1) % 7,
        })
    
    language_bytes = {
        "Python": rng.randint(100000, 500000),
        "JavaScript": rng.randint(50000, 200000),
        "TypeScript": rng.randint(30000, 150000),
        "Go": rng.randint(10000, 80000),
        "Rust": rng.randint(5000, 50000),
    }
    
    top_5 = sorted(language_bytes.items(), key=lambda x: x[1], reverse=True)[:5]
    language_bytes = dict(top_5)
    
    return {
        "username": username,
        "avatar_url": None,
        "year": year,
        "total_commits": total_commits,
        "public_commits": int(total_commits * 0.7),
        "private_commits": int(total_commits * 0.3),
        "total_contributions": total_commits + rng.randint(50, 200),
        "contribution_days": contribution_days,
        "language_bytes": language_bytes,
        "total_stars": rng.randint(10, 500),
        "stars_this_year": rng.randint(0, 50),
        "issues": rng.randint(10, 100),
        "pull_requests": rng.randint(20, 150),
        "reviews": rng.randint(10, 80),
    }


def get_quantwz_demo_data() -> dict[str, Any]:
    """
    Get demo data matching the reference image for @quantwz.
    
    Returns exact values from the reference card for testing.
    """
    contribution_days = []
    start_date = datetime(2026, 1, 1)
    
    march_days = list(range(59, 90))
    monday_indices = [i for i in range(365) if (start_date + timedelta(days=i)).weekday() == 0]
    
    for day_offset in range(365):
        date = start_date + timedelta(days=day_offset)
        
        if day_offset in march_days[:2]:
            count = 1
        elif day_offset in monday_indices[:2]:
            count = 1
        else:
            count = 0
        
        contribution_days.append({
            "date": date.strftime("%Y-%m-%d"),
            "count": count,
            "weekday": (date.weekday() + 1) % 7,
        })
    
    return {
        "username": "quantwz",
        "avatar_url": None,
        "year": 2026,
        "total_commits": 2,
        "public_commits": 2,
        "private_commits": 0,
        "total_contributions": 2,
        "contribution_days": contribution_days,
        "language_bytes": {
            "Python": 50000,
            "Jupyter Notebook": 30000,
            "HTML": 10000,
        },
        "total_stars": 2,
        "stars_this_year": 2,
        "issues": 0,
        "pull_requests": 0,
        "reviews": 0,
    }
