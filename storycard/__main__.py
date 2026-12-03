"""CLI entry point for storycard."""

import argparse
import os
import sys

from .github_api import GitHubAPI
from .stats import compute_stats
from .renderer import render_card
from .demo import get_demo_data


def main():
    parser = argparse.ArgumentParser(
        prog="storycard",
        description="Generate a 'Year in Code' story card for a GitHub user.",
    )
    parser.add_argument(
        "--user",
        required=True,
        help="GitHub username to generate card for",
    )
    parser.add_argument(
        "--year",
        type=int,
        default=2026,
        help="Year to generate stats for (default: 2026)",
    )
    parser.add_argument(
        "--out",
        default="card.png",
        help="Output file path (default: card.png)",
    )
    parser.add_argument(
        "--show-public-repos",
        action="store_true",
        help="Show top public repositories on the card",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use demo data instead of fetching from GitHub",
    )

    args = parser.parse_args()

    if args.demo:
        print(f"Using demo data for @{args.user}...")
        raw_data = get_demo_data(args.user, args.year)
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            print(
                "Error: GITHUB_TOKEN environment variable not set.",
                file=sys.stderr,
            )
            print(
                "Set it with: export GITHUB_TOKEN=your_token_here",
                file=sys.stderr,
            )
            sys.exit(1)

        print(f"Fetching GitHub data for @{args.user} ({args.year})...")
        api = GitHubAPI(token)
        raw_data = api.fetch_user_data(args.user, args.year)

    print("Computing statistics...")
    stats = compute_stats(raw_data, show_repos=args.show_public_repos)

    print(f"Rendering card to {args.out}...")
    render_card(stats, args.out)

    print(f"Done! Card saved to {args.out}")


if __name__ == "__main__":
    main()
