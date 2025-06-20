import argparse
import logging
from pathlib import Path

from clan_cli.completions import add_dynamic_completer, complete_machines
from clan_lib.machines.machines import Machine
from clan_lib.ssh.remote import Remote

log = logging.getLogger(__name__)


def upload_secret_vars(
    machine: Machine, host: Remote, *, nix_options: list[str] | None
) -> None:
    machine.secret_vars_store(nix_options=nix_options).upload(
        host, phases=["activation", "users", "services"], nix_options=nix_options
    )


def populate_secret_vars(
    machine: Machine, directory: Path, *, nix_options: list[str] | None
) -> None:
    machine.secret_vars_store(nix_options=nix_options).populate_dir(
        directory, phases=["activation", "users", "services"], nix_options=nix_options
    )


def upload_command(args: argparse.Namespace) -> None:
    machine = Machine(name=args.machine, flake=args.flake)
    directory = None
    if args.directory:
        directory = Path(args.directory)
        directory.mkdir(parents=True, exist_ok=True)
        populate_secret_vars(machine, directory, nix_options=args.option)
        return

    with (
        machine.target_host(nix_options=args.option).ssh_control_master() as host,
        host.become_root() as host,
    ):
        upload_secret_vars(machine, host, nix_options=args.option)


def register_upload_parser(parser: argparse.ArgumentParser) -> None:
    machines_parser = parser.add_argument(
        "machine",
        help="The machine to upload secrets to",
    )
    add_dynamic_completer(machines_parser, complete_machines)

    parser.add_argument(
        "--directory",
        help="If provided, secrets will be copied into this directory instead of the remote server",
    )
    parser.set_defaults(func=upload_command)
