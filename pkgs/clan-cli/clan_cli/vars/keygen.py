import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

from clan_cli.secrets.key import generate_key
from clan_cli.secrets.sops import maybe_get_admin_public_keys
from clan_cli.secrets.users import add_user
from clan_lib.api import API
from clan_lib.errors import ClanError

log = logging.getLogger(__name__)


# TODO: Unify with "create clan" should be done automatically
@API.register
def create_secrets_user(
    flake_dir: Path, user: str | None = None, force: bool = False
) -> None:
    """
    initialize sops keys for vars
    """
    if user is None:
        try:
            user = getpass.getuser()
        except Exception as e:
            msg = "No user provided and could not determine current user. Please provide an explicit username via argument"
            raise ClanError(msg) from e
    pub_keys = maybe_get_admin_public_keys()
    if not pub_keys:
        pub_keys = [generate_key()]
    # TODO set flake_dir=flake.path / "vars"
    add_user(
        flake_dir=flake_dir,
        name=user,
        keys=pub_keys,
        force=force,
    )


def create_secrets_user_interactive(
    flake_dir: Path, user: str | None = None, force: bool = False
) -> None:
    """
    Initialize sops keys for vars interactively.
    """
    if user is None:
        try:
            user = getpass.getuser()
        except Exception as e:
            msg = "No user provided and could not determine current user. Please provide an explicit username via argument"
            raise ClanError(msg) from e
    pub_keys = maybe_get_admin_public_keys()
    if pub_keys:
        # let the user select which of the keys to use
        log.info(
            "\nFound existing admin keys on this machine, please choose the key to use for this clan:"
        )
        for i, key in enumerate(pub_keys):
            log.info(f"{i + 1}: {key}")
        choice = None
        while (
            not choice
            or not choice.isdigit()
            or int(choice) < 1
            or int(choice) > len(pub_keys)
        ):
            choice = input("Enter the number of the key to use: ").strip()
        if choice:
            choice_index = int(choice) - 1
            log.info(f"Using key: {pub_keys[choice_index]}")
            pub_keys = [pub_keys[choice_index]]
    else:
        log.info(
            "\nNo admin keys found on this machine, generating a new key for sops."
        )
        pub_keys = [generate_key()]
        # make sure the user backups the generated key
        log.info("Please backup the generated key, it is required to decrypt secrets.")
        confirm = None
        while not confirm or confirm.lower() != "y":
            log.info(
                "Yes, I have backed up the key file printed above. Confirm [y/N]: "
            )
            confirm = input().strip().lower()
            if confirm != "y":
                log.error("You must backup the key before proceeding.")

    # persist the generated or chosen admin pubkey in the repo
    add_user(
        flake_dir=flake_dir,
        name=user,
        keys=pub_keys,
        force=force,
    )


def create_secrets_user_auto(
    flake_dir: Path, user: str | None = None, force: bool = False
) -> None:
    """
    Detect if the user is in interactive mode or not and choose the appropriate routine.
    """
    if sys.stdin.isatty():
        create_secrets_user_interactive(
            flake_dir=flake_dir,
            user=user,
            force=force,
        )
    else:
        create_secrets_user(
            flake_dir=flake_dir,
            user=user,
            force=force,
        )


def _command(
    args: argparse.Namespace,
) -> None:
    create_secrets_user_auto(
        flake_dir=args.flake.path,
        user=args.user,
        force=args.force,
    )


def register_keygen_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--user",
        help="The user to generate the keys for. Default: current user",
        default=None,
    )

    parser.add_argument(
        "-f", "--force", help="overwrite existing user", action="store_true"
    )

    parser.set_defaults(func=_command)
