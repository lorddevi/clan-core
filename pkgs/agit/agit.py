import argparse
import subprocess
import sys


class GitError(Exception):
    """Exception raised for git command failures."""


class AGitWorkflow:
    """Simplified AGit workflow wrapper for Gitea."""

    def __init__(self) -> None:
        """Initialize AGit wrapper."""

    def _run_git_command(
        self, args: list[str], capture_output: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Run a git command with error handling."""
        cmd: list[str] = ["git"] + args

        try:
            result: subprocess.CompletedProcess[str] = subprocess.run(
                cmd, capture_output=capture_output, text=True, check=True
            )
            return result
        except subprocess.CalledProcessError as e:
            raise GitError(f"Git command failed: {' '.join(cmd)}\n{e.stderr}")

    def push_agit(
        self,
        target_branch: str,
        topic: str,
        title: str,
        description: str = "",
        force: bool = False,
        remote: str = "origin",
    ) -> None:
        """Push commits using AGit workflow to create a pull request."""
        if not topic.strip():
            raise GitError("Topic name cannot be empty")

        if not title.strip():
            raise GitError("PR title cannot be empty")

        # Prepare push options for AGit workflow
        push_options: list[str] = [f"-o title={title}"]

        if description.strip():
            push_options.append(f"-o description={description}")

        if topic.strip():
            push_options.append(f"-o topic={topic}")

        if force:
            push_options.append("-o force-push")

        # AGit uses special ref format: refs/for/<target-branch>/<topic>
        ref: str = f"HEAD:refs/for/{target_branch}/{topic}"

        # Build git push command
        push_args: list[str] = ["push"] + push_options + [remote, ref]

        print(f"Creating AGit PR: {title}")
        print(f"Target branch: {target_branch}")
        print(f"Topic: {topic}")

        # Execute the push
        try:
            self._run_git_command(push_args, capture_output=False)
            print("✓ AGit PR created successfully!")
        except GitError as e:
            if "remote rejected" in str(e).lower():
                raise GitError(
                    "Push rejected by remote. Possible reasons:\n"
                    "- AGit workflow not enabled on the Gitea instance\n"
                    "- Insufficient permissions\n"
                    "- Branch protection rules"
                )
            raise

    def pull_topic(
        self, topic: str, target_branch: str = "main", remote: str = "origin"
    ) -> None:
        """Pull/checkout an AGit topic locally."""
        try:
            # Fetch the AGit ref for the topic
            print(f"Fetching topic '{topic}'...")
            fetch_args: list[str] = [
                "fetch",
                remote,
                f"refs/for/{target_branch}/{topic}:agit-{topic}",
            ]
            self._run_git_command(fetch_args, capture_output=False)

            # Checkout the topic branch
            print(f"Checking out topic '{topic}'...")
            checkout_args: list[str] = ["checkout", f"agit-{topic}"]
            self._run_git_command(checkout_args, capture_output=False)

            print(
                f"✓ Successfully checked out topic '{topic}' to branch 'agit-{topic}'"
            )
        except GitError as e:
            raise GitError(f"Failed to pull topic '{topic}': {e}")


def main() -> int:
    """Main entry point for the AGit workflow wrapper."""

    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Simplified AGit workflow script for Gitea",
        epilog="""
Examples:
  %(prog)s push --topic my-feature --title "Add awesome feature"
  %(prog)s pull --topic my-feature
        """,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Subcommands
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser] = (
        parser.add_subparsers(dest="command", help="Available commands")
    )

    # Push command
    push_parser: argparse.ArgumentParser = subparsers.add_parser(
        "push", help="Push commits using AGit workflow"
    )
    push_parser.add_argument(
        "--topic", "-t", required=True, help="Topic name for the PR"
    )
    push_parser.add_argument("--title", required=True, help="Pull request title")
    push_parser.add_argument(
        "--description", "-d", default="", help="Pull request description"
    )
    push_parser.add_argument(
        "--target-branch", "-b", default="main", help="Target branch (default: main)"
    )
    push_parser.add_argument("--force", "-f", action="store_true", help="Force push")
    push_parser.add_argument(
        "--remote", "-r", default="origin", help="Remote name (default: origin)"
    )

    # Pull command
    pull_parser: argparse.ArgumentParser = subparsers.add_parser(
        "pull", help="Pull/checkout an AGit topic locally"
    )
    pull_parser.add_argument("--topic", "-t", required=True, help="Topic name to pull")
    pull_parser.add_argument(
        "--target-branch", "-b", default="main", help="Target branch (default: main)"
    )
    pull_parser.add_argument(
        "--remote", "-r", default="origin", help="Remote name (default: origin)"
    )

    args: argparse.Namespace = parser.parse_args()

    # Handle no command
    if not args.command:
        parser.print_help()
        return 1

    try:
        agit: AGitWorkflow = AGitWorkflow()

        if args.command == "push":
            agit.push_agit(
                target_branch=args.target_branch,
                topic=args.topic,
                title=args.title,
                description=args.description,
                force=args.force,
                remote=args.remote,
            )

        elif args.command == "pull":
            agit.pull_topic(
                topic=args.topic, target_branch=args.target_branch, remote=args.remote
            )

        return 0

    except GitError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAborted by user", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
