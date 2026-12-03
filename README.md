# Storycard

Generate beautiful "Year in Code" story cards for GitHub users.

![Example Card](examples/demo_card.png)

Storycard creates a 1080x1920 PNG story card summarizing your GitHub activity for a given year, including:

- **Top languages** you coded in
- **Peak moments** - your best month and weekday
- **Total commits** (including private contributions)
- **Longest streak** of consecutive coding days
- **Stars earned** on your repositories
- **Contribution grid** visualization

## Installation

```bash
git clone https://github.com/YOUR_USERNAME/storycard.git
cd storycard
pip install -r requirements.txt
```

## Usage

### Basic Usage

```bash
export GITHUB_TOKEN=your_github_token
python -m storycard --user quantwz --year 2026 --out card.png
```

### Demo Mode (No Token Required)

Generate a card with synthetic demo data:

```bash
python -m storycard --user yourname --year 2026 --out card.png --demo
```

### Counting Bot/Agent Commits (`--scope owned-repos`)

By default, storycard uses GitHub's contribution graph which only credits commits to the actual commit author. If you use Cursor agents, GitHub bots, or other automation that commits on your behalf, those commits won't appear on your card.

Use `--scope owned-repos` to count **all commits** in repositories you own:

```bash
python -m storycard --user quantwz --year 2026 --scope owned-repos --out card.png
```

This mode:
- Lists all repositories where you are the owner (public + private)
- Scans **all branches** in each repo (not just default branch)
- Skips branches whose head commit is older than the year start (optimization)
- Counts **all commits** in the target year by **any author** (you, bots, Cursor agents, collaborators)
- De-duplicates commits by SHA (same commit in multiple branches = 1 commit)
- Builds the contribution grid, peak month, best weekday, and streak from these commits
- Counts all PRs opened in your repos with a single efficient query
- Sums stars across all your owned repos
- Warns if your token can only access a subset of your repos (e.g., fine-grained token)

### Options

| Option | Description |
|--------|-------------|
| `--user USERNAME` | GitHub username (required) |
| `--year YEAR` | Year to generate stats for (default: 2026) |
| `--out FILE` | Output file path (default: card.png) |
| `--scope MODE` | `contributions` (default) or `owned-repos` - see below |
| `--show-public-repos` | Show top public repositories on the card |
| `--demo` | Use demo data instead of fetching from GitHub |

#### Scope Modes

| Mode | What it counts |
|------|----------------|
| `contributions` | Commits credited to your GitHub contribution graph (default) |
| `owned-repos` | ALL commits in repos you own, by any author including bots/agents |

## GitHub Token Setup

To fetch your real GitHub data (including private contributions), you need a personal access token.

### Required Token Scopes

For **public contributions only**:
- `read:user` - Read user profile data

For **private contributions** and `--scope owned-repos` (recommended):
- `read:user` - Read user profile data
- `repo` - Access repository data (needed for private repos and commit history)

### Creating a Token

1. Go to [GitHub Settings > Developer Settings > Personal Access Tokens](https://github.com/settings/tokens)
2. Click "Generate new token (classic)"
3. Select the scopes listed above
4. Copy the token and set it as an environment variable:

```bash
export GITHUB_TOKEN=ghp_your_token_here
```

## Privacy

**Storycard is privacy-first by design:**

- Only **aggregated statistics** are shown on the card
- **No private repository names** are ever displayed or logged
- Private contribution counts are included in totals but not itemized
- The `--show-public-repos` flag only shows public repositories you own
- In `--scope owned-repos` mode, private repos are processed but never named

Your token is only used to fetch data from GitHub's API and is never stored, logged, or transmitted elsewhere.

## Running Tests

```bash
pytest tests/ -v
```

## GitHub Actions Workflow

This repo includes a GitHub Actions workflow that can generate cards without committing private stats.

### Setup

1. Add your GitHub token as a repository secret named `GH_TOKEN`
2. Go to Actions > "Generate Story Card" > Run workflow
3. Enter your username and year
4. Download the generated card from the workflow artifacts

**Note:** The generated card is uploaded as an artifact, not committed to the repository, ensuring no private statistics are ever stored in git history.

## Example

The `examples/` directory contains a demo card generated with synthetic data:

```bash
python -m storycard --user demo --year 2026 --out examples/demo_card.png --demo
```

## License

MIT License - see LICENSE file for details.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.
