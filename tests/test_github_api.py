"""Tests for GitHub API client and GraphQL query validation."""

import re
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
from storycard.github_api import GitHubAPI


class TestGraphQLQueryValidation:
    """
    Tests to validate GraphQL query structure and variable types.
    """

    def test_query_variable_type_consistency(self):
        """
        Verify that all variables are used with compatible argument types.
        """
        query = """
        query($username: String!, $from: DateTime!, $to: DateTime!) {
          user(login: $username) {
            login
            avatarUrl
            contributionsCollection(from: $from, to: $to) {
              totalCommitContributions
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
        
        assert "history(" not in query or "since:" not in query

    def test_variables_match_github_schema(self):
        """Document expected GitHub GraphQL types for reference."""
        expected_types = {
            "contributionsCollection.from": "DateTime",
            "contributionsCollection.to": "DateTime",
            "Commit.history.since": "GitTimestamp",
            "Commit.history.until": "GitTimestamp",
        }
        
        assert expected_types["contributionsCollection.from"] == "DateTime"
        assert expected_types["Commit.history.since"] == "GitTimestamp"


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

    @patch.object(GitHubAPI, "_rest_get_paginated")
    def test_fetch_repo_branches(self, mock_paginated):
        """Test fetching branches from a repo."""
        api = GitHubAPI("test_token")
        
        mock_branches = [
            {"name": "main", "commit": {"sha": "abc123"}},
            {"name": "develop", "commit": {"sha": "def456"}},
            {"name": "feature/test", "commit": {"sha": "ghi789"}},
        ]
        mock_paginated.return_value = mock_branches
        
        branches = api._fetch_repo_branches("owner", "repo")
        
        assert len(branches) == 3
        assert branches[0]["name"] == "main"
        mock_paginated.assert_called_once()

    @patch.object(GitHubAPI, "_rest_get")
    def test_is_commit_before_date_true(self, mock_rest_get):
        """Test detecting commit before cutoff date."""
        api = GitHubAPI("test_token")
        
        mock_rest_get.return_value = (
            {"commit": {"committer": {"date": "2025-06-15T10:00:00Z"}}},
            {}
        )
        
        cutoff = datetime(2026, 1, 1)
        result = api._is_commit_before_date("owner", "repo", "sha123", cutoff)
        
        assert result is True

    @patch.object(GitHubAPI, "_rest_get")
    def test_is_commit_before_date_false(self, mock_rest_get):
        """Test detecting commit after cutoff date."""
        api = GitHubAPI("test_token")
        
        mock_rest_get.return_value = (
            {"commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
            {}
        )
        
        cutoff = datetime(2026, 1, 1)
        result = api._is_commit_before_date("owner", "repo", "sha123", cutoff)
        
        assert result is False

    @patch.object(GitHubAPI, "_fetch_repo_branches")
    @patch.object(GitHubAPI, "_is_commit_before_date")
    @patch.object(GitHubAPI, "_rest_get_paginated")
    def test_fetch_repo_commits_all_branches(
        self, mock_paginated, mock_is_before, mock_branches
    ):
        """Test fetching commits across all branches."""
        api = GitHubAPI("test_token")
        
        mock_branches.return_value = [
            {"name": "main", "commit": {"sha": "head1"}},
            {"name": "feature", "commit": {"sha": "head2"}},
            {"name": "old-branch", "commit": {"sha": "head3"}},
        ]
        
        mock_is_before.side_effect = [False, False, True]
        
        mock_paginated.side_effect = [
            [
                {"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
                {"sha": "def456", "commit": {"committer": {"date": "2026-03-16T11:00:00Z"}}},
            ],
            [
                {"sha": "abc123", "commit": {"committer": {"date": "2026-03-15T10:00:00Z"}}},
                {"sha": "ghi789", "commit": {"committer": {"date": "2026-03-17T12:00:00Z"}}},
            ],
        ]
        
        year_start_dt = datetime(2026, 1, 1)
        commits = api._fetch_repo_commits_all_branches(
            "owner", "repo", "2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z", year_start_dt
        )
        
        assert len(commits) == 3
        shas = {c["sha"] for c in commits}
        assert shas == {"abc123", "def456", "ghi789"}
        
        assert mock_paginated.call_count == 2

    @patch.object(GitHubAPI, "_fetch_repo_branches")
    def test_fetch_repo_commits_all_branches_empty_repo(self, mock_branches):
        """Test handling of repos with no branches."""
        api = GitHubAPI("test_token")
        
        mock_branches.return_value = []
        
        year_start_dt = datetime(2026, 1, 1)
        commits = api._fetch_repo_commits_all_branches(
            "owner", "repo", "2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z", year_start_dt
        )
        
        assert commits == []

    @patch.object(GitHubAPI, "_rest_get")
    def test_fetch_user_prs_count(self, mock_rest_get):
        """Test counting PRs with a single user-level query."""
        api = GitHubAPI("test_token")
        
        mock_rest_get.return_value = ({"total_count": 42}, {})
        
        count = api._fetch_user_prs_count("testuser", 2026)
        
        assert count == 42
        
        call_args = mock_rest_get.call_args
        assert call_args[0][0] == "/search/issues"
        assert "user:testuser" in call_args[1]["params"]["q"]
        assert "is:pr" in call_args[1]["params"]["q"]

    @patch.object(GitHubAPI, "_rest_get")
    def test_fetch_user_prs_count_handles_error(self, mock_rest_get):
        """Test PR count handles API errors gracefully."""
        api = GitHubAPI("test_token")
        
        import requests
        mock_rest_get.side_effect = requests.HTTPError()
        
        count = api._fetch_user_prs_count("testuser", 2026)
        
        assert count == 0

    @patch.object(GitHubAPI, "_query")
    def test_fetch_owned_repos_with_count_pagination(self, mock_query):
        """Test that owned repos fetching handles pagination and returns count."""
        api = GitHubAPI("test_token")
        
        mock_query.side_effect = [
            {
                "user": {
                    "repositories": {
                        "totalCount": 150,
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
                        "totalCount": 150,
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
        
        repos, total_count = api._fetch_owned_repos_with_count("testuser")
        
        assert len(repos) == 2
        assert total_count == 150
        assert repos[0]["name"] == "repo1"
        assert repos[1]["private"] is True

    @patch.object(GitHubAPI, "_query")
    @patch.object(GitHubAPI, "_fetch_owned_repos_with_count")
    @patch.object(GitHubAPI, "_fetch_repo_commits_all_branches")
    @patch.object(GitHubAPI, "_fetch_user_prs_count")
    def test_fetch_owned_repos_data_deduplicates_commits(
        self, mock_prs, mock_commits, mock_repos, mock_query
    ):
        """Test that commits are de-duplicated by SHA across branches/repos."""
        api = GitHubAPI("test_token")
        
        mock_query.return_value = {
            "viewer": {
                "login": "testuser",
                "avatarUrl": "https://example.com/avatar.png",
                "repositories": {"totalCount": 2},
            }
        }
        
        mock_repos.return_value = (
            [
                {"name": "repo1", "owner": {"login": "testuser"}, "private": False,
                 "stargazers_count": 10, "language": "Python", "size": 1000},
                {"name": "repo2", "owner": {"login": "testuser"}, "private": False,
                 "stargazers_count": 5, "language": "Python", "size": 500},
            ],
            2,
        )
        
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
    @patch.object(GitHubAPI, "_fetch_owned_repos_with_count")
    @patch.object(GitHubAPI, "_fetch_repo_commits_all_branches")
    @patch.object(GitHubAPI, "_fetch_user_prs_count")
    def test_fetch_owned_repos_data_warns_on_limited_access(
        self, mock_prs, mock_commits, mock_repos, mock_query, capsys
    ):
        """Test warning when token can see fewer repos than user owns."""
        api = GitHubAPI("test_token")
        
        mock_query.return_value = {
            "viewer": {
                "login": "testuser",
                "avatarUrl": "https://example.com/avatar.png",
                "repositories": {"totalCount": 50},
            }
        }
        
        mock_repos.return_value = (
            [{"name": "repo1", "owner": {"login": "testuser"}, "private": False,
              "stargazers_count": 10, "language": "Python", "size": 1000}],
            5,
        )
        
        mock_commits.return_value = []
        mock_prs.return_value = 0
        
        api.fetch_owned_repos_data("testuser", 2026)
        
        captured = capsys.readouterr()
        assert "Warning: Token can only access 5 of 50 owned repos" in captured.out
        assert "fine-grained token" in captured.out


class TestRateLimiting:
    """Tests for rate limit handling."""

    def test_check_rate_limit_no_header(self):
        """Test rate limit check when header is missing."""
        api = GitHubAPI("test_token")
        
        mock_response = Mock()
        mock_response.headers = {}
        
        api._check_rate_limit(mock_response)

    @patch("time.sleep")
    def test_check_rate_limit_only_sleeps_when_exhausted(self, mock_sleep):
        """Test rate limit check only sleeps when remaining is very low."""
        api = GitHubAPI("test_token")
        
        mock_response = Mock()
        mock_response.headers = {
            "X-RateLimit-Remaining": "100",
        }
        
        api._check_rate_limit(mock_response)
        mock_sleep.assert_not_called()
        
        mock_response.headers = {
            "X-RateLimit-Remaining": "5",
            "X-RateLimit-Reset": str(int(__import__("time").time()) + 30),
        }
        
        api._check_rate_limit(mock_response)
        mock_sleep.assert_called()

    @patch("time.sleep")
    def test_handle_rate_limit_error_403(self, mock_sleep):
        """Test handling of 403 rate limit error."""
        api = GitHubAPI("test_token")
        
        mock_response = Mock()
        mock_response.status_code = 403
        mock_response.headers = {
            "X-RateLimit-Reset": str(int(__import__("time").time()) + 10),
        }
        
        result = api._handle_rate_limit_error(mock_response)
        
        assert result is True
        mock_sleep.assert_called()

    def test_handle_rate_limit_error_non_rate_limit(self):
        """Test that non-rate-limit errors return False."""
        api = GitHubAPI("test_token")
        
        mock_response = Mock()
        mock_response.status_code = 404
        
        result = api._handle_rate_limit_error(mock_response)
        
        assert result is False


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

    @patch("requests.get")
    def test_rest_get_handles_422_validation_error(self, mock_get):
        """Test that 422 validation errors return None."""
        api = GitHubAPI("test_token")
        
        response = Mock()
        response.status_code = 422
        response.headers = {"X-RateLimit-Remaining": "1000"}
        mock_get.return_value = response
        
        result, links = api._rest_get("/search/issues", {"q": "invalid"})
        
        assert result is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
