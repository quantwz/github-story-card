"""CLI entry point for storycard."""

import argparse
import os
import sys

from .github_api import GitHubAPI
from .stats import compute_stats
from .renderer import render_card
from .demo import get_demo_data


SCOPE_CONTRIBUTIONS = "contributions"
SCOPE_OWNED_REPOS = "owned-repos"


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
        "--scope",
        choices=[SCOPE_CONTRIBUTIONS, SCOPE_OWNED_REPOS],
        default=SCOPE_CONTRIBUTIONS,
        help=(
            f"Data scope: '{SCOPE_CONTRIBUTIONS}' counts commits credited to your "
            f"GitHub contribution graph (default); '{SCOPE_OWNED_REPOS}' counts ALL "
            "commits in repos you own by any author including bots/agents, across "
            "all branches, de-duplicated by SHA"
        ),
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

        api = GitHubAPI(token)

        if args.scope == SCOPE_OWNED_REPOS:
            print(f"Fetching owned-repos data for @{args.user} ({args.year})...")
            print("  (counting ALL commits by any author, including bots/agents)")
            raw_data = api.fetch_owned_repos_data(args.user, args.year)
        else:
            print(f"Fetching contribution data for @{args.user} ({args.year})...")
            raw_data = api.fetch_user_data(args.user, args.year)

    print("Computing statistics...")
    stats = compute_stats(raw_data, show_repos=args.show_public_repos)

    print(f"Rendering card to {args.out}...")
    render_card(stats, args.out)

    print(f"Done! Card saved to {args.out}")


if __name__ == "__main__":
    main()
