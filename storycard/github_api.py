"""GitHub API client for fetching user contribution data."""

import re
import time
import requests
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any


GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
REST_API_BASE = "https://api.github.com"

RATE_LIMIT_THRESHOLD = 10
RATE_LIMIT_BACKOFF = 30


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
        self._last_core_remaining: int | None = None
        self._last_search_remaining: int | None = None

    def _check_rate_limit(self, response: requests.Response, is_search: bool = False) -> None:
        """
        Check rate limit and sleep only if truly exhausted.
        
        Only backs off on 403/429 responses or when remaining is near 0.
        """
        remaining = response.headers.get("X-RateLimit-Remaining")
        if remaining:
            remaining_int = int(remaining)
            if is_search:
                self._last_search_remaining = remaining_int
            else:
                self._last_core_remaining = remaining_int

            if remaining_int <= RATE_LIMIT_THRESHOLD:
                reset_time = response.headers.get("X-RateLimit-Reset")
                if reset_time:
                    sleep_time = max(1, int(reset_time) - int(time.time()) + 1)
                    resource = "search" if is_search else "core"
                    print(f"\n  Rate limit exhausted ({resource}), sleeping {sleep_time}s...")
                    time.sleep(min(sleep_time, RATE_LIMIT_BACKOFF))

    def _handle_rate_limit_error(self, response: requests.Response) -> bool:
        """Handle 403/429 rate limit errors. Returns True if should retry."""
        if response.status_code in (403, 429):
            reset_time = response.headers.get("X-RateLimit-Reset")
            if reset_time:
                sleep_time = max(1, int(reset_time) - int(time.time()) + 1)
                print(f"\n  Rate limited (HTTP {response.status_code}), sleeping {sleep_time}s...")
                time.sleep(min(sleep_time, RATE_LIMIT_BACKOFF))
                return True
        return False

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
        
        if self._handle_rate_limit_error(response):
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
        self, endpoint: str, params: dict | None = None, is_search: bool = False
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
        
        if self._handle_rate_limit_error(response):
            response = requests.get(
                url,
                headers=self.headers,
                params=params,
                timeout=30,
            )
        
        self._check_rate_limit(response, is_search=is_search)

        if response.status_code == 409:
            return None, {}
        
        if response.status_code == 422:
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
        self, endpoint: str, params: dict | None = None, max_pages: int = 100,
        is_search: bool = False
    ) -> list[Any]:
        """Fetch all pages of a REST endpoint."""
        all_items = []
        params = dict(params or {})
        params.setdefault("per_page", 100)

        for _ in range(max_pages):
            data, links = self._rest_get(endpoint, params, is_search=is_search)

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

        viewer_query = """
        query {
          viewer {
            login
            avatarUrl
            repositories(ownerAffiliations: [OWNER]) {
              totalCount
            }
          }
        }
        """
        viewer_data = self._query(viewer_query)
        viewer_login = viewer_data["viewer"]["login"]
        avatar_url = viewer_data["viewer"]["avatarUrl"]
        total_owned_count = viewer_data["viewer"]["repositories"]["totalCount"]

        if viewer_login.lower() != username.lower():
            print(
                f"  Warning: Token owner ({viewer_login}) differs from "
                f"requested user ({username}). Using token owner's repos."
            )
            username = viewer_login

        repos, accessible_count = self._fetch_owned_repos_with_count(username)
        
        if accessible_count < total_owned_count:
            print(
                f"  Warning: Token can only access {accessible_count} of "
                f"{total_owned_count} owned repos. Using a fine-grained token "
                f"limited to selected repos? Stats will be incomplete."
            )
        
        print(f"  Found {len(repos)} accessible owned repositories")

        year_start = f"{year}-01-01T00:00:00Z"
        year_end = f"{year}-12-31T23:59:59Z"
        year_start_dt = datetime(year, 1, 1)

        all_commit_shas: set[str] = set()
        commit_dates: list[str] = []
        language_bytes: dict[str, int] = {}
        total_stars = 0
        repos_with_activity = 0

        for i, repo in enumerate(repos):
            repo_name = repo["name"]
            owner = repo["owner"]["login"]
            is_private = repo["private"]

            print(
                f"  [{i + 1}/{len(repos)}] Scanning branches"
                + (" (private)" if is_private else "")
                + "...",
                end="",
                flush=True,
            )

            repo_commits = self._fetch_repo_commits_all_branches(
                owner, repo_name, year_start, year_end, year_start_dt
            )

            new_commits = 0
            for commit in repo_commits:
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
            print(f" {new_commits} commits")

        print(f"  Processed {len(repos)} repos, {repos_with_activity} had activity")
        print(f"  Total unique commits: {len(all_commit_shas)}")

        print(f"  Counting PRs...", end="", flush=True)
        total_prs = self._fetch_user_prs_count(username, year)
        print(f" {total_prs} PRs")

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

    def _fetch_owned_repos_with_count(self, username: str) -> tuple[list[dict], int]:
        """
        Fetch all repositories owned by the user with pagination.
        
        Returns (repos_list, total_accessible_count).
        """
        repos: list[dict] = []
        cursor = None
        total_accessible = 0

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
                  totalCount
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
            
            if cursor is None:
                total_accessible = repo_data["totalCount"]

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

        return repos, total_accessible

    def _fetch_repo_commits_all_branches(
        self, owner: str, repo: str, since: str, until: str, year_start_dt: datetime
    ) -> list[dict]:
        """
        Fetch all commits in a repo within the date range, across all branches.
        
        Lists branches, skips those with head commit older than year start,
        fetches commits per branch with sha=<branch>, de-duplicates by SHA.
        """
        branches = self._fetch_repo_branches(owner, repo)
        if not branches:
            return []

        all_commits: dict[str, dict] = {}
        branches_scanned = 0
        branches_skipped = 0

        for branch in branches:
            branch_name = branch["name"]
            head_sha = branch.get("commit", {}).get("sha")
            
            if head_sha and self._is_commit_before_date(owner, repo, head_sha, year_start_dt):
                branches_skipped += 1
                continue

            branches_scanned += 1
            
            try:
                commits = self._rest_get_paginated(
                    f"/repos/{owner}/{repo}/commits",
                    params={
                        "sha": branch_name,
                        "since": since,
                        "until": until,
                        "per_page": 100,
                    },
                    max_pages=20,
                )
                for commit in commits:
                    sha = commit["sha"]
                    if sha not in all_commits:
                        all_commits[sha] = commit
            except requests.HTTPError:
                continue

        return list(all_commits.values())

    def _fetch_repo_branches(self, owner: str, repo: str) -> list[dict]:
        """Fetch all branches for a repository."""
        try:
            branches = self._rest_get_paginated(
                f"/repos/{owner}/{repo}/branches",
                params={"per_page": 100},
                max_pages=10,
            )
            return branches
        except requests.HTTPError:
            return []

    def _is_commit_before_date(
        self, owner: str, repo: str, sha: str, cutoff: datetime
    ) -> bool:
        """
        Check if a commit's date is before the cutoff.
        
        Used to skip branches whose head is older than the year start.
        """
        try:
            data, _ = self._rest_get(f"/repos/{owner}/{repo}/commits/{sha}")
            if data and "commit" in data:
                date_str = data["commit"]["committer"]["date"]
                commit_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                return commit_date.replace(tzinfo=None) < cutoff
        except (requests.HTTPError, KeyError, ValueError):
            pass
        return False

    def _fetch_user_prs_count(self, username: str, year: int) -> int:
        """
        Count all PRs opened by the user (or in their repos) during the year.
        
        Uses a single search query to avoid per-repo rate limits.
        """
        query = f"user:{username} is:pr created:{year}-01-01..{year}-12-31"

        try:
            data, _ = self._rest_get(
                "/search/issues",
                params={"q": query, "per_page": 1},
                is_search=True,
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

        is_leap = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
        days_in_year = 366 if is_leap else 365

        for day_offset in range(days_in_year):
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
