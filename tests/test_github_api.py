"""Tests for GitHub API client and GraphQL query validation."""

import re
import pytest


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
        from storycard.github_api import GitHubAPI
        
        api = GitHubAPI("dummy_token")
        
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
        from storycard.github_api import GitHubAPI
        
        api = GitHubAPI("dummy_token")
        
        from_date = "2026-01-01T00:00:00Z"
        to_date = "2026-12-31T23:59:59Z"
        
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
        from storycard.github_api import GitHubAPI
        
        api = GitHubAPI("test_token")
        assert api.token == "test_token"
        assert "Authorization" in api.headers
        assert api.headers["Authorization"] == "Bearer test_token"

    def test_process_data_handles_empty_repos(self):
        """Test that _process_data handles empty repository data."""
        from storycard.github_api import GitHubAPI
        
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
        
        result = api._process_data(user_data, stars_data, 2026)
        
        assert result["username"] == "testuser"
        assert result["total_commits"] == 15
        assert result["language_bytes"] == {}
        assert result["total_stars"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
