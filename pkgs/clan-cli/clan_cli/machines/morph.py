import argparse
import shutil
import stat


from clan_cli.templates import copy_from_nixstore

from tempfile import TemporaryDirectory


from clan_cli.cmd import Log

import os

import random
import json
import logging
import os
import re
import shlex
import sys

from pathlib import Path

from clan_cli.dirs import get_clan_flake_toplevel_or_env

from clan_cli.api import API
from clan_cli.async_run import AsyncContext, AsyncOpts, AsyncRuntime, is_async_cancelled
from clan_cli.clan_uri import FlakeId
from clan_cli.cmd import MsgColor, RunOpts, run
from clan_cli.colors import AnsiColor
from clan_cli.completions import (
    add_dynamic_completer,
    complete_machines,
)
from clan_cli.errors import ClanError
from clan_cli.facts.generate import generate_facts
from clan_cli.facts.upload import upload_secrets
from clan_cli.inventory import Machine as InventoryMachine
from clan_cli.machines.machines import Machine
from clan_cli.nix import nix_command, nix_metadata, nix_build
from clan_cli.ssh.host import Host, HostKeyCheck
from clan_cli.vars.generate import generate_vars
from clan_cli.vars.upload import upload_secret_vars
from clan_cli.machines.create import CreateOptions, create_machine

from .inventory import get_all_machines, get_selected_machines

log = logging.getLogger(__name__)


def is_local_input(node: dict[str, dict[str, str]]) -> bool:
    locked = node.get("locked")
    if not locked:
        return False
    # matches path and git+file://
    return (
        locked["type"] == "path"
        or re.match(r"^\w+\+file://", locked.get("url", "")) is not None
    )

def random_hostname():
    adjectives = ["wacky", "happy", "fluffy", "silly", "quirky", "zany", "bouncy"]
    nouns = ["unicorn", "penguin", "goose", "ninja", "octopus", "hamster", "robot"]
    adjective = random.choice(adjectives)
    noun = random.choice(nouns)
    return f"{adjective}-{noun}"



def morph_machine(flake: FlakeId, template_name:str, ask_confirmation:bool) -> None:

    cmd = nix_command(
        [
            "flake",
            "archive",
            "--json",
            f"{flake}",
        ]
    )

    archive_json = run(cmd, RunOpts( error_msg="Failed to archive flake for morphing")).stdout.rstrip()
    archive_path = json.loads(archive_json)["path"]

    with TemporaryDirectory(prefix="morph-") as temp_dir:

        flakedir = Path(temp_dir)/"flake"

        flakedir.mkdir(parents=True, exist_ok=True)
        run(["cp", "-r", archive_path+"/.", str(flakedir)])
        run(["chmod", "-R" , "+w", str(flakedir)])

        os.chdir(flakedir)

        name = random_hostname()
        create_opts = CreateOptions(
                template_name=template_name,
                machine = InventoryMachine(name=name), clan_dir = FlakeId(str(flakedir)))
        create_machine(create_opts, commit=False)

        machine = Machine(name=name, flake=FlakeId(str(flakedir)))

        generate_vars([machine], generator_name=None, regenerate=False)

        machine.secret_vars_store.populate_dir(output_dir=Path("/run/secrets"), phases=["activation", "users","services"])


        run(["nixos-facter", "-o", f"{flakedir}/machines/{name}/facter.json"]).stdout

        # facter_json = run(["nixos-facter"]).stdout
        # run(["cp", "facter.json", f"{flakedir}/machines/{name}/facter.json"]).stdout

        result_path = run(nix_build([f'{flakedir}#nixosConfigurations.{name}.config.system.build.toplevel'])).stdout.rstrip()

        ropts = RunOpts(log=Log.BOTH)

        run([f'{result_path}/sw/bin/nixos-rebuild','dry-activate', '--flake', f'{flakedir}#{name}'],ropts).stdout.rstrip()

        if ask_confirmation:
            log.warning("ARE YOU SURE YOU WANT TO DO THIS?")
            log.warning("You should have read and understood all of the above and know what you are doing.")

            ask = input(f"Do you really want convert this machine into {name}? If to continue, type in the new machine name: ")
            if ask != name:
                return None

        # run([f'{result_path}/sw/bin/nixos-rebuild','switch', '--flake', f'{flakedir}#{name}'],ropts).stdout.rstrip()


def morph_command(args: argparse.Namespace) -> None:

    if args.flake:
        clan_dir = args.flake
    else:
        tmp = get_clan_flake_toplevel_or_env()
        clan_dir = FlakeId(str(tmp)) if tmp else None

    if not clan_dir:
        msg = "No clan found."
        description = (
            "Run this command in a clan directory or specify the --flake option"
        )
        raise ClanError(msg, description=description)

    opts = CreateOptions(
        clan_dir=clan_dir,
        machine= InventoryMachine(),
    )

    morph_machine(flake =FlakeId(str(args.flake)), template_name= args.template_name, ask_confirmation=args.confirm_firing)


def register_morph_parser(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(func=morph_command)

    parser.add_argument(
        "template_name",
        default="new-machine",
        type=str,
        help="The name of the template to use",
        nargs="?",
    )

    parser.add_argument(
            "--i-will-be-fired-for-using-this",
            dest = "confirm_firing",
            default=True,
            action="store_false",
            help="Don't use unless you know what you are doing!")
