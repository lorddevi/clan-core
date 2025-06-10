import argparse
import subprocess
import sys
import urllib.parse
import urllib.request
from typing import Optional, Tuple

# push origin HEAD:refs/for/main
# HEAD: The target branch
# origin: The target repository (not a fork!)
# HEAD: The local branch containing the changes you are proposing
TARGET_REMOTE_REPOSITORY = "origin"


class GitError(Exception):
    """Exception raised for git command failures."""


class AGitError(Exception):
    """Exception raised for AGit workflow specific errors."""


def _run_git_command(
    args: list[str], capture_output: bool = True, check: bool = True
) -> subprocess.CompletedProcess:
    """Run a git command with error handling."""
    cmd = ["git"] + args
    try:
        result = subprocess.run(
            cmd, capture_output=capture_output, text=True, check=check
        )
        return result
    except subprocess.CalledProcessError as e:
        raise GitError(f"Git command failed: {' '.join(cmd)}\n{e.stderr}")


def _get_current_branch() -> str:
    """Get the current git branch name."""
    result = _run_git_command(["rev-parse", "--abbrev-ref", "HEAD"])
    return result.stdout.strip()


def _get_remote_url(remote: str = "origin") -> str:
    """Get the remote URL for the specified remote."""
    result = _run_git_command(["remote", "get-url", remote])
    return result.stdout.strip()


def _parse_gitea_url(remote_url: str) -> tuple[str, str, str]:
    """Parse Gitea remote URL to extract server, owner, and repo."""
    # Handle SSH URLs: git@server:owner/repo.git
    if remote_url.startswith(("git@", "gitea@")):
        parts = remote_url.replace("git@", "").replace(".git", "")
        server_part, path_part = parts.split(":", 1)
        server_url = f"https://{server_part}"
        owner, repo = path_part.split("/", 1)
        return server_url, owner, repo

    # Handle HTTPS URLs: https://server/owner/repo.git
    if remote_url.startswith("https://"):
        parsed = urllib.parse.urlparse(remote_url)
        server_url = f"{parsed.scheme}://{parsed.netloc}"
        path_parts = parsed.path.strip("/").replace(".git", "").split("/")
        if len(path_parts) < 2:
            error = f"Invalid repository URL format: {remote_url}"
            raise AGitError(error)
        owner, repo = path_parts[-2], path_parts[-1]
        return server_url, owner, repo

    error = f"Unsupported remote URL format: {remote_url}"
    raise AGitError(error)


def run_git_command(command: list) -> Tuple[int, str, str]:
    """Run a git command and return exit code, stdout, and stderr."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return 1, "", str(e)


def get_latest_commit_info() -> Tuple[str, str]:
    """Get the title and body of the latest commit."""
    # Get the full commit message
    exit_code, commit_msg, error = run_git_command(
        ["git", "log", "-1", "--pretty=format:%B"]
    )

    if exit_code != 0:
        print(f"Error getting commit info: {error}")
        sys.exit(1)

    # Split into title and body
    lines = commit_msg.strip().split("\n")
    title = lines[0].strip() if lines else ""

    # Join remaining lines as body, removing empty lines at the start
    body_lines = []
    for line in lines[1:]:
        if body_lines or line.strip():  # Start collecting after first non-empty line
            body_lines.append(line)

    body = "\n".join(body_lines).strip()

    return title, body


parser = argparse.ArgumentParser(
    description="AGit workflow wrapper for Gitea",
    epilog="""
Examples:
  %(prog)s create
  %(prog)s push --topic my-feature --title "Add awesome feature"
  %(prog)s push --topic bugfix-123 --title "Fix critical bug" --target-branch main
  %(prog)s list

Environment variables:
  GITEA_TOKEN    API token for authentication (optional but recommended)

Git config:
  gitea.token    Alternative way to set API token
        """,
    formatter_class=argparse.RawDescriptionHelpFormatter,
)
parser.add_argument("create", nargs="*", default=[])
parser.add_argument("push", action="store_true")
parser.add_argument("pull", action="store_true")
parser.add_argument("list", action="store_true")
args = parser.parse_args()

print(args)
print(_get_remote_url())
print(get_latest_commit_info())
print(_parse_gitea_url(_get_remote_url()))
print(_parse_gitea_url(_get_remote_url()))
