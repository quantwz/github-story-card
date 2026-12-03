"""GitHub API client for fetching user contribution data."""

import re
import time
import requests
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any


GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
REST_API_BASE = "https://api.github.com"

RATE_LIMIT_BUFFER = 100
RATE_LIMIT_SLEEP = 60


class GitHubAPI:
    """Client for fetching GitHub user contribution data via GraphQL and REST."""

    def __init__(self, token: str):
        self.token = token
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _check_rate_limit(self, response: requests.Response) -> None:
        """Check rate limit and sleep if needed."""
        remaining = response.headers.get("X-RateLimit-Remaining")
        if remaining and int(remaining) < RATE_LIMIT_BUFFER:
            reset_time = response.headers.get("X-RateLimit-Reset")
            if reset_time:
                sleep_time = max(1, int(reset_time) - int(time.time()) + 1)
                print(f"  Rate limit low, sleeping {sleep_time}s...")
                time.sleep(min(sleep_time, RATE_LIMIT_SLEEP))

    def _query(self, query: str, variables: dict | None = None) -> dict:
        """Execute a GraphQL query."""
        payload = {"query": query}
        if variables:
            payload["variables"] = variables

        response = requests.post(
            GRAPHQL_ENDPOINT,
            headers=self.headers,
            json=payload,
            timeout=30,
        )
        self._check_rate_limit(response)
        response.raise_for_status()

        result = response.json()
        if "errors" in result:
            raise RuntimeError(f"GraphQL errors: {result['errors']}")

        return result["data"]

    def _rest_get(
        self, endpoint: str, params: dict | None = None
    ) -> tuple[Any, dict[str, str]]:
        """
        Execute a REST API GET request.
        
        Returns (json_data, link_headers).
        """
        url = f"{REST_API_BASE}{endpoint}"
        response = requests.get(
            url,
            headers=self.headers,
            params=params,
            timeout=30,
        )
        self._check_rate_limit(response)

        if response.status_code == 409:
            return None, {}

        response.raise_for_status()

        links = {}
        if "Link" in response.headers:
            for part in response.headers["Link"].split(","):
                match = re.match(r'<([^>]+)>;\s*rel="(\w+)"', part.strip())
                if match:
                    links[match.group(2)] = match.group(1)

        return response.json(), links

    def _rest_get_paginated(
        self, endpoint: str, params: dict | None = None, max_pages: int = 100
    ) -> list[Any]:
        """Fetch all pages of a REST endpoint."""
        all_items = []
        params = dict(params or {})
        params.setdefault("per_page", 100)

        for _ in range(max_pages):
            data, links = self._rest_get(endpoint, params)

            if data is None:
                break

            if isinstance(data, list):
                all_items.extend(data)
            else:
                all_items.append(data)

            if "next" not in links:
                break

            next_url = links["next"]
            match = re.search(r"[?&]page=(\d+)", next_url)
            if match:
                params["page"] = int(match.group(1))
            else:
                break

        return all_items

    def fetch_user_data(self, username: str, year: int) -> dict[str, Any]:
        """
        Fetch user data based on GitHub's contribution graph.
        
        This counts only commits credited to the user's contribution graph.
        Returns aggregated data - no private repo names are included.
        """
        from_date = f"{year}-01-01T00:00:00Z"
        to_date = f"{year}-12-31T23:59:59Z"

        query = """
        query($username: String!, $from: DateTime!, $to: DateTime!) {
          user(login: $username) {
            login
            avatarUrl
            contributionsCollection(from: $from, to: $to) {
              totalCommitContributions
              restrictedContributionsCount
              totalIssueContributions
              totalPullRequestContributions
              totalPullRequestReviewContributions
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    contributionCount
                    date
                    weekday
                  }
                }
              }
            }
            repositories(first: 100, ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER], orderBy: {field: PUSHED_AT, direction: DESC}) {
              nodes {
                isPrivate
                stargazerCount
                languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
                  edges {
                    size
                    node {
                      name
                    }
                  }
                }
              }
            }
            starredRepositories {
              totalCount
            }
            repositoriesContributedTo(first: 100, contributionTypes: [COMMIT], includeUserRepositories: true) {
              nodes {
                isPrivate
                stargazerCount
              }
            }
          }
        }
        """

        variables = {
            "username": username,
            "from": from_date,
            "to": to_date,
        }

        data = self._query(query, variables)
        user_data = data["user"]

        if not user_data:
            raise ValueError(f"User '{username}' not found")

        stars_query = """
        query($username: String!) {
          user(login: $username) {
            repositories(first: 100, ownerAffiliations: [OWNER]) {
              nodes {
                stargazerCount
                createdAt
              }
            }
          }
        }
        """
        stars_data = self._query(stars_query, {"username": username})

        return self._process_contribution_data(user_data, stars_data, year)

    def _process_contribution_data(
        self, user_data: dict, stars_data: dict, year: int
    ) -> dict[str, Any]:
        """Process raw API data into aggregated stats (contribution graph mode)."""
        contrib = user_data["contributionsCollection"]
        calendar = contrib["contributionCalendar"]

        contribution_days = []
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                contribution_days.append(
                    {
                        "date": day["date"],
                        "count": day["contributionCount"],
                        "weekday": day["weekday"],
                    }
                )

        language_bytes: dict[str, int] = {}
        for repo in user_data["repositories"]["nodes"]:
            if repo["languages"]:
                for edge in repo["languages"]["edges"]:
                    lang = edge["node"]["name"]
                    size = edge["size"]
                    language_bytes[lang] = language_bytes.get(lang, 0) + size

        total_stars = sum(
            repo["stargazerCount"]
            for repo in user_data["repositories"]["nodes"]
            if not repo["isPrivate"]
        )

        stars_this_year = 0
        for repo in stars_data["user"]["repositories"]["nodes"]:
            created = datetime.fromisoformat(repo["createdAt"].replace("Z", "+00:00"))
            if created.year == year:
                stars_this_year += repo["stargazerCount"]

        return {
            "username": user_data["login"],
            "avatar_url": user_data["avatarUrl"],
            "year": year,
            "total_commits": (
                contrib["totalCommitContributions"]
                + contrib["restrictedContributionsCount"]
            ),
            "public_commits": contrib["totalCommitContributions"],
            "private_commits": contrib["restrictedContributionsCount"],
            "total_contributions": calendar["totalContributions"],
            "contribution_days": contribution_days,
            "language_bytes": language_bytes,
            "total_stars": total_stars,
            "stars_this_year": stars_this_year,
            "issues": contrib["totalIssueContributions"],
            "pull_requests": contrib["totalPullRequestContributions"],
            "reviews": contrib["totalPullRequestReviewContributions"],
        }

    def fetch_owned_repos_data(self, username: str, year: int) -> dict[str, Any]:
        """
        Fetch data for all repositories owned by the user.
        
        This mode counts ALL commits in owned repos by any author (including
        bots and Cursor agents), across all branches, de-duplicated by SHA.
        
        Returns aggregated data - no private repo names are included.
        """
        print(f"  Fetching owned repositories...")

        viewer_data = self._query(
            """
            query {
              viewer {
                login
                avatarUrl
              }
            }
            """
        )
        viewer_login = viewer_data["viewer"]["login"]
        avatar_url = viewer_data["viewer"]["avatarUrl"]

        if viewer_login.lower() != username.lower():
            print(
                f"  Warning: Token owner ({viewer_login}) differs from "
                f"requested user ({username}). Using token owner's repos."
            )
            username = viewer_login

        repos = self._fetch_owned_repos(username)
        print(f"  Found {len(repos)} owned repositories")

        from_date = f"{year}-01-01T00:00:00Z"
        to_date = f"{year}-12-31T23:59:59Z"

        all_commit_shas: set[str] = set()
        commit_dates: list[str] = []
        language_bytes: dict[str, int] = {}
        total_stars = 0
        total_prs = 0
        repos_with_activity = 0

        for i, repo in enumerate(repos):
            repo_name = repo["name"]
            owner = repo["owner"]["login"]
            is_private = repo["private"]

            print(
                f"  Processing repo {i + 1}/{len(repos)}"
                + (" (private)" if is_private else "")
                + "...",
                end="\r",
            )

            commits = self._fetch_repo_commits(owner, repo_name, from_date, to_date)

            new_commits = 0
            for commit in commits:
                sha = commit["sha"]
                if sha not in all_commit_shas:
                    all_commit_shas.add(sha)
                    new_commits += 1

                    commit_date = commit["commit"]["committer"]["date"][:10]
                    commit_dates.append(commit_date)

            if new_commits > 0:
                repos_with_activity += 1

                if repo.get("language"):
                    lang = repo["language"]
                    size = repo.get("size", 1000)
                    language_bytes[lang] = language_bytes.get(lang, 0) + size

            total_stars += repo.get("stargazers_count", 0)

            prs = self._fetch_repo_prs_count(owner, repo_name, year)
            total_prs += prs

        print(f"\n  Processed {len(repos)} repos, {repos_with_activity} had activity")
        print(f"  Total unique commits: {len(all_commit_shas)}")

        contribution_days = self._build_contribution_days(commit_dates, year)

        return {
            "username": username,
            "avatar_url": avatar_url,
            "year": year,
            "total_commits": len(all_commit_shas),
            "public_commits": len(all_commit_shas),
            "private_commits": 0,
            "total_contributions": len(all_commit_shas),
            "contribution_days": contribution_days,
            "language_bytes": language_bytes,
            "total_stars": total_stars,
            "stars_this_year": total_stars,
            "issues": 0,
            "pull_requests": total_prs,
            "reviews": 0,
        }

    def _fetch_owned_repos(self, username: str) -> list[dict]:
        """Fetch all repositories owned by the user with pagination."""
        repos: list[dict] = []
        cursor = None

        while True:
            query = """
            query($username: String!, $cursor: String) {
              user(login: $username) {
                repositories(
                  first: 100,
                  after: $cursor,
                  ownerAffiliations: [OWNER],
                  orderBy: {field: UPDATED_AT, direction: DESC}
                ) {
                  pageInfo {
                    hasNextPage
                    endCursor
                  }
                  nodes {
                    name
                    owner { login }
                    isPrivate
                    stargazerCount
                    primaryLanguage { name }
                    diskUsage
                  }
                }
              }
            }
            """

            data = self._query(query, {"username": username, "cursor": cursor})
            repo_data = data["user"]["repositories"]

            for node in repo_data["nodes"]:
                repos.append(
                    {
                        "name": node["name"],
                        "owner": {"login": node["owner"]["login"]},
                        "private": node["isPrivate"],
                        "stargazers_count": node["stargazerCount"],
                        "language": (
                            node["primaryLanguage"]["name"]
                            if node["primaryLanguage"]
                            else None
                        ),
                        "size": node["diskUsage"] or 0,
                    }
                )

            if not repo_data["pageInfo"]["hasNextPage"]:
                break
            cursor = repo_data["pageInfo"]["endCursor"]

        return repos

    def _fetch_repo_commits(
        self, owner: str, repo: str, since: str, until: str
    ) -> list[dict]:
        """
        Fetch all commits in a repo within the date range.
        
        Uses REST API which returns commits from all branches by default.
        Handles empty repos (409) gracefully.
        """
        try:
            commits = self._rest_get_paginated(
                f"/repos/{owner}/{repo}/commits",
                params={"since": since, "until": until, "per_page": 100},
                max_pages=50,
            )
            return commits
        except requests.HTTPError as e:
            if e.response.status_code == 409:
                return []
            raise

    def _fetch_repo_prs_count(self, owner: str, repo: str, year: int) -> int:
        """Count PRs opened in the repo during the year."""
        query = f"repo:{owner}/{repo} is:pr created:{year}-01-01..{year}-12-31"

        try:
            data, _ = self._rest_get(
                "/search/issues", params={"q": query, "per_page": 1}
            )
            if data:
                return data.get("total_count", 0)
        except requests.HTTPError:
            pass

        return 0

    def _build_contribution_days(
        self, commit_dates: list[str], year: int
    ) -> list[dict]:
        """
        Build contribution_days structure from commit dates.
        
        Creates an entry for each day of the year with commit counts.
        """
        date_counts: dict[str, int] = defaultdict(int)
        for date_str in commit_dates:
            if date_str.startswith(str(year)):
                date_counts[date_str] += 1

        contribution_days = []
        start_date = datetime(year, 1, 1)

        for day_offset in range(365 + (1 if year % 4 == 0 else 0)):
            date = start_date + timedelta(days=day_offset)
            if date.year != year:
                break

            date_str = date.strftime("%Y-%m-%d")
            weekday = (date.weekday() + 1) % 7

            contribution_days.append(
                {
                    "date": date_str,
                    "count": date_counts.get(date_str, 0),
                    "weekday": weekday,
                }
            )

        return contribution_days
