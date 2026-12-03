"""GitHub API client for fetching user contribution data."""

import requests
from datetime import datetime
from typing import Any


GRAPHQL_ENDPOINT = "https://api.github.com/graphql"


class GitHubAPI:
    """Client for fetching GitHub user contribution data via GraphQL."""

    def __init__(self, token: str):
        self.token = token
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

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
        response.raise_for_status()

        result = response.json()
        if "errors" in result:
            raise RuntimeError(f"GraphQL errors: {result['errors']}")

        return result["data"]

    def fetch_user_data(self, username: str, year: int) -> dict[str, Any]:
        """
        Fetch comprehensive user data for a given year.
        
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
                defaultBranchRef {
                  target {
                    ... on Commit {
                      history(first: 0, since: $from, until: $to) {
                        totalCount
                      }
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

        return self._process_data(user_data, stars_data, year)

    def _process_data(
        self, user_data: dict, stars_data: dict, year: int
    ) -> dict[str, Any]:
        """Process raw API data into aggregated stats."""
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

        year_start = datetime(year, 1, 1)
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
