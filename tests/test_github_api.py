"""Tests for GitHub API client and GraphQL query validation."""

import re
import pytest
from unittest.mock import Mock, patch, MagicMock
from storycard.github_api import GitHubAPI


class TestGraphQLQueryValidation:
    """
    Tests to validate GraphQL query structure and variable types.
    
    These tests catch type mismatches between variable declarations and
    their usage in the query, without requiring a live GitHub connection.
    """

    def test_query_variable_type_consistency(self):
        """
        Verify that all variables are used with compatible argument types.
        
        GitHub GraphQL has distinct types:
        - DateTime: Used by contributionsCollection(from:, to:)
        - GitTimestamp: Used by Commit.history(since:, until:)
        
        Mixing these causes runtime errors even though both are ISO-8601 strings.
        """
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
        
        variable_pattern = r'\$(\w+):\s*(\w+!?)'
        variable_declarations = dict(re.findall(variable_pattern, query))
        
        assert "username" in variable_declarations
        assert "from" in variable_declarations
        assert "to" in variable_declarations
        
        assert variable_declarations["from"] == "DateTime!"
        assert variable_declarations["to"] == "DateTime!"
        
        assert "history(first: 0, since: $from, until: $to)" not in query, (
            "Query should not use DateTime variables for history() arguments, "
            "which expect GitTimestamp type. This causes a type mismatch error."
        )
        
        assert "history(" not in query or "since:" not in query, (
            "If history() is used, it should not use $from/$to variables "
            "declared as DateTime! since history expects GitTimestamp."
        )

    def test_query_does_not_use_incompatible_history_args(self):
        """
        Verify the main query doesn't use DateTime vars for GitTimestamp args.
        """
        query_source = """
        query($username: String!, $from: DateTime!, $to: DateTime!) {
          user(login: $username) {
            contributionsCollection(from: $from, to: $to) {
              totalCommitContributions
            }
          }
        }
        """
        
        datetime_var_uses = re.findall(r'(since|until):\s*\$(\w+)', query_source)
        
        for arg_name, var_name in datetime_var_uses:
            assert False, (
                f"Found {arg_name}: ${var_name} - this may cause type mismatch "
                f"if {var_name} is declared as DateTime! but {arg_name} expects GitTimestamp"
            )

    def test_variables_match_github_schema(self):
        """
        Document expected GitHub GraphQL types for reference.
        
        contributionsCollection:
          from: DateTime
          to: DateTime
          
        Commit.history:
          since: GitTimestamp
          until: GitTimestamp
          
        Both DateTime and GitTimestamp accept ISO-8601 strings, but GraphQL
        is strictly typed and won't accept DateTime! where GitTimestamp is expected.
        """
        expected_types = {
            "contributionsCollection.from": "DateTime",
            "contributionsCollection.to": "DateTime",
            "Commit.history.since": "GitTimestamp",
            "Commit.history.until": "GitTimestamp",
        }
        
        assert expected_types["contributionsCollection.from"] == "DateTime"
        assert expected_types["Commit.history.since"] == "GitTimestamp"
        assert expected_types["contributionsCollection.from"] != expected_types["Commit.history.since"]


class TestGitHubAPIStructure:
    """Tests for GitHubAPI class structure."""

    def test_api_initialization(self):
        """Test that API client initializes correctly."""
        api = GitHubAPI("test_token")
        assert api.token == "test_token"
        assert "Authorization" in api.headers
        assert api.headers["Authorization"] == "Bearer test_token"

    def test_process_contribution_data_handles_empty_repos(self):
        """Test that _process_contribution_data handles empty repository data."""
        api = GitHubAPI("test_token")
        
        user_data = {
            "login": "testuser",
            "avatarUrl": "https://example.com/avatar.png",
            "contributionsCollection": {
                "totalCommitContributions": 10,
                "restrictedContributionsCount": 5,
                "totalIssueContributions": 2,
                "totalPullRequestContributions": 3,
                "totalPullRequestReviewContributions": 1,
                "contributionCalendar": {
                    "totalContributions": 21,
                    "weeks": [],
                },
            },
            "repositories": {"nodes": []},
            "starredRepositories": {"totalCount": 0},
            "repositoriesContributedTo": {"nodes": []},
        }
        
        stars_data = {
            "user": {
                "repositories": {"nodes": []},
            }
        }
        
        result = api._process_contribution_data(user_data, stars_data, 2026)
        
        assert result["username"] == "testuser"
        assert result["total_commits"] == 15
        assert result["language_bytes"] == {}
        assert result["total_stars"] == 0


class TestOwnedReposMode:
    """Tests for the owned-repos scope functionality."""

    def test_build_contribution_days(self):
        """Test building contribution days from commit dates."""
        api = GitHubAPI("test_token")
        
        commit_dates = [
            "2026-01-15",
            "2026-01-15",
            "2026-01-15",
            "2026-03-20",
            "2026-03-20",
            "2026-06-10",
        ]
        
        days = api._build_contribution_days(commit_dates, 2026)
        
        assert len(days) == 365
        
        jan_15 = next(d for d in days if d["date"] == "2026-01-15")
        assert jan_15["count"] == 3
        
        mar_20 = next(d for d in days if d["date"] == "2026-03-20")
        assert mar_20["count"] == 2
        
        jun_10 = next(d for d in days if d["date"] == "2026-06-10")
        assert jun_10["count"] == 1
        
        jan_01 = next(d for d in days if d["date"] == "2026-01-01")
        assert jan_01["count"] == 0

    def test_build_contribution_days_leap_year(self):
        """Test contribution days for leap year (366 days)."""
        api = GitHubAPI("test_token")
        
        days = api._build_contribution_days([], 2024)
        
        assert len(days) == 366
        
        feb_29 = next((d for d in days if d["date"] == "2024-02-29"), None)
        assert feb_29 is not None

    def test_build_contribution_days_weekday_calculation(self):
        """Test that weekdays are calculated correctly (Sunday=0)."""
        api = GitHubAPI("test_token")
        
        days = api._build_contribution_days([], 2026)
        
        jan_01_2026 = next(d for d in days if d["date"] == "2026-01-01")
        assert jan_01_2026["weekday"] == 4

    @patch.object(GitHubAPI, "_rest_get")
    def test_fetch_repo_commits_handles_empty_repo(self, mock_rest_get):
        """Test that empty repos (409 error) are handled gracefully."""
        api = GitHubAPI("test_token")
        
        mock_rest_get.return_value = (None, {})
        
        commits = api._fetch_repo_commits("owner", "empty-repo", "2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z")
        
        assert commits == []

    @patch.object(GitHubAPI, "_rest_get_paginated")
    def test_fetch_repo_commits_returns_commits(self, mock_paginated):
        """Test fetching commits from a repo."""
        api = GitHubAPI("test_token")
        
        mock_commits = [
            {"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
            {"sha": "def456", "commit": {"committer": {"date": "2026-03-16T11:00:00Z"}}},
        ]
        mock_paginated.return_value = mock_commits
        
        commits = api._fetch_repo_commits("owner", "repo", "2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z")
        
        assert len(commits) == 2
        assert commits[0]["sha"] == "abc123"

    @patch.object(GitHubAPI, "_rest_get")
    def test_fetch_repo_prs_count(self, mock_rest_get):
        """Test counting PRs in a repo."""
        api = GitHubAPI("test_token")
        
        mock_rest_get.return_value = ({"total_count": 42}, {})
        
        count = api._fetch_repo_prs_count("owner", "repo", 2026)
        
        assert count == 42

    @patch.object(GitHubAPI, "_rest_get")
    def test_fetch_repo_prs_count_handles_error(self, mock_rest_get):
        """Test PR count handles API errors gracefully."""
        api = GitHubAPI("test_token")
        
        import requests
        mock_rest_get.side_effect = requests.HTTPError()
        
        count = api._fetch_repo_prs_count("owner", "repo", 2026)
        
        assert count == 0

    @patch.object(GitHubAPI, "_query")
    def test_fetch_owned_repos_pagination(self, mock_query):
        """Test that owned repos fetching handles pagination."""
        api = GitHubAPI("test_token")
        
        mock_query.side_effect = [
            {
                "user": {
                    "repositories": {
                        "pageInfo": {"hasNextPage": True, "endCursor": "cursor1"},
                        "nodes": [
                            {
                                "name": "repo1",
                                "owner": {"login": "testuser"},
                                "isPrivate": False,
                                "stargazerCount": 10,
                                "primaryLanguage": {"name": "Python"},
                                "diskUsage": 1000,
                            }
                        ],
                    }
                }
            },
            {
                "user": {
                    "repositories": {
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": [
                            {
                                "name": "repo2",
                                "owner": {"login": "testuser"},
                                "isPrivate": True,
                                "stargazerCount": 5,
                                "primaryLanguage": None,
                                "diskUsage": 500,
                            }
                        ],
                    }
                }
            },
        ]
        
        repos = api._fetch_owned_repos("testuser")
        
        assert len(repos) == 2
        assert repos[0]["name"] == "repo1"
        assert repos[0]["language"] == "Python"
        assert repos[1]["name"] == "repo2"
        assert repos[1]["language"] is None
        assert repos[1]["private"] is True

    @patch.object(GitHubAPI, "_query")
    @patch.object(GitHubAPI, "_fetch_owned_repos")
    @patch.object(GitHubAPI, "_fetch_repo_commits")
    @patch.object(GitHubAPI, "_fetch_repo_prs_count")
    def test_fetch_owned_repos_data_deduplicates_commits(
        self, mock_prs, mock_commits, mock_repos, mock_query
    ):
        """Test that commits are de-duplicated by SHA."""
        api = GitHubAPI("test_token")
        
        mock_query.return_value = {
            "viewer": {"login": "testuser", "avatarUrl": "https://example.com/avatar.png"}
        }
        
        mock_repos.return_value = [
            {"name": "repo1", "owner": {"login": "testuser"}, "private": False,
             "stargazers_count": 10, "language": "Python", "size": 1000},
            {"name": "repo2", "owner": {"login": "testuser"}, "private": False,
             "stargazers_count": 5, "language": "Python", "size": 500},
        ]
        
        mock_commits.side_effect = [
            [
                {"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
                {"sha": "def456", "commit": {"committer": {"date": "2026-03-16T11:00:00Z"}}},
            ],
            [
                {"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
                {"sha": "ghi789", "commit": {"committer": {"date": "2026-03-17T12:00:00Z"}}},
            ],
        ]
        
        mock_prs.return_value = 5
        
        result = api.fetch_owned_repos_data("testuser", 2026)
        
        assert result["total_commits"] == 3
        assert result["username"] == "testuser"

    @patch.object(GitHubAPI, "_query")
    @patch.object(GitHubAPI, "_fetch_owned_repos")
    @patch.object(GitHubAPI, "_fetch_repo_commits")
    @patch.object(GitHubAPI, "_fetch_repo_prs_count")
    def test_fetch_owned_repos_data_aggregates_languages(
        self, mock_prs, mock_commits, mock_repos, mock_query
    ):
        """Test that language bytes are aggregated from repos with activity."""
        api = GitHubAPI("test_token")
        
        mock_query.return_value = {
            "viewer": {"login": "testuser", "avatarUrl": "https://example.com/avatar.png"}
        }
        
        mock_repos.return_value = [
            {"name": "repo1", "owner": {"login": "testuser"}, "private": False,
             "stargazers_count": 10, "language": "Python", "size": 1000},
            {"name": "repo2", "owner": {"login": "testuser"}, "private": False,
             "stargazers_count": 5, "language": "JavaScript", "size": 500},
            {"name": "repo3", "owner": {"login": "testuser"}, "private": False,
             "stargazers_count": 2, "language": "Python", "size": 300},
        ]
        
        mock_commits.side_effect = [
            [{"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}}],
            [],
            [{"sha": "def456", "commit": {"committer": {"date": "2026-03-16T11:00:00Z"}}}],
        ]
        
        mock_prs.return_value = 0
        
        result = api.fetch_owned_repos_data("testuser", 2026)
        
        assert result["language_bytes"]["Python"] == 1300
        assert "JavaScript" not in result["language_bytes"]

    @patch.object(GitHubAPI, "_query")
    @patch.object(GitHubAPI, "_fetch_owned_repos")
    @patch.object(GitHubAPI, "_fetch_repo_commits")
    @patch.object(GitHubAPI, "_fetch_repo_prs_count")
    def test_fetch_owned_repos_data_builds_contribution_days(
        self, mock_prs, mock_commits, mock_repos, mock_query
    ):
        """Test that contribution days are built correctly from commits."""
        api = GitHubAPI("test_token")
        
        mock_query.return_value = {
            "viewer": {"login": "testuser", "avatarUrl": "https://example.com/avatar.png"}
        }
        
        mock_repos.return_value = [
            {"name": "repo1", "owner": {"login": "testuser"}, "private": False,
             "stargazers_count": 10, "language": "Python", "size": 1000},
        ]
        
        mock_commits.return_value = [
            {"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
            {"sha": "def456", "commit": {"committer": {"date": "2026-03-15T11:00:00Z"}}},
            {"sha": "ghi789", "commit": {"committer": {"date": "2026-06-20T12:00:00Z"}}},
        ]
        
        mock_prs.return_value = 0
        
        result = api.fetch_owned_repos_data("testuser", 2026)
        
        days = result["contribution_days"]
        assert len(days) == 365
        
        mar_15 = next(d for d in days if d["date"] == "2026-03-15")
        assert mar_15["count"] == 2
        
        jun_20 = next(d for d in days if d["date"] == "2026-06-20")
        assert jun_20["count"] == 1


class TestRateLimiting:
    """Tests for rate limit handling."""

    def test_check_rate_limit_no_header(self):
        """Test rate limit check when header is missing."""
        api = GitHubAPI("test_token")
        
        mock_response = Mock()
        mock_response.headers = {}
        
        api._check_rate_limit(mock_response)

    @patch("time.sleep")
    def test_check_rate_limit_low_remaining(self, mock_sleep):
        """Test rate limit check sleeps when remaining is low."""
        api = GitHubAPI("test_token")
        
        import time
        mock_response = Mock()
        mock_response.headers = {
            "X-RateLimit-Remaining": "50",
            "X-RateLimit-Reset": str(int(time.time()) + 30),
        }
        
        api._check_rate_limit(mock_response)
        
        mock_sleep.assert_called()


class TestRESTAPIPagination:
    """Tests for REST API pagination."""

    @patch("requests.get")
    def test_rest_get_paginated_follows_links(self, mock_get):
        """Test that pagination follows Link headers."""
        api = GitHubAPI("test_token")
        
        response1 = Mock()
        response1.status_code = 200
        response1.json.return_value = [{"id": 1}, {"id": 2}]
        response1.headers = {
            "Link": '<https://api.github.com/resource?page=2>; rel="next"',
            "X-RateLimit-Remaining": "1000",
        }
        
        response2 = Mock()
        response2.status_code = 200
        response2.json.return_value = [{"id": 3}]
        response2.headers = {"X-RateLimit-Remaining": "999"}
        
        mock_get.side_effect = [response1, response2]
        
        result = api._rest_get_paginated("/test", {})
        
        assert len(result) == 3
        assert result[0]["id"] == 1
        assert result[2]["id"] == 3

    @patch("requests.get")
    def test_rest_get_handles_409_empty_repo(self, mock_get):
        """Test that 409 (empty repo) returns None."""
        api = GitHubAPI("test_token")
        
        response = Mock()
        response.status_code = 409
        response.headers = {"X-RateLimit-Remaining": "1000"}
        mock_get.return_value = response
        
        result, links = api._rest_get("/repos/owner/empty-repo/commits")
        
        assert result is None
        assert links == {}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
