import pytest

from clan_lib.custom_logger import setup_logging

# collect_ignore = ["./nixpkgs"]

pytest_plugins = [
    "clan_lib.tests.temporary_dir",
    "clan_lib.tests.root",
    "clan_lib.tests.age_keys",
    "clan_lib.tests.gpg_keys",
    "clan_lib.tests.git_repo",
    "clan_lib.tests.sshd",
    "clan_lib.tests.command",
    "clan_lib.tests.ports",
    "clan_lib.tests.hosts",
    "clan_lib.tests.runtime",
    "clan_lib.tests.fixtures_flakes",
    "clan_lib.tests.stdout",
    "clan_lib.tests.nix_config",
]


# Executed on pytest session start
def pytest_sessionstart(session: pytest.Session) -> None:
    # This function will be called once at the beginning of the test session
    print("Starting pytest session")
    # You can access the session config, items, testsfailed, etc.
    print(f"Session config: {session.config}")

    setup_logging(level="INFO")
