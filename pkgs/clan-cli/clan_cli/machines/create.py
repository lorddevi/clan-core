import argparse
import logging
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from clan_cli.api import API
from clan_cli.clan.create import git_command
from clan_cli.clan_uri import ClanURI, FlakeId
from clan_cli.cmd import Log, run
from clan_cli.dirs import clan_templates, get_clan_flake_toplevel_or_env
from clan_cli.errors import ClanError
from clan_cli.inventory import Machine as InventoryMachine
from clan_cli.inventory import MachineDeploy, load_inventory_eval, set_inventory
from clan_cli.machines.list import list_nixos_machines
from clan_cli.nix import nix_command

log = logging.getLogger(__name__)


def validate_directory(root_dir: Path) -> None:
    machines_dir = root_dir / "machines"
    for root, _, files in root_dir.walk():
        for file in files:
            file_path = Path(root) / file
            if not file_path.is_relative_to(machines_dir):
                msg = f"File {file_path} is not in the 'machines' directory."
                log.error(msg)
                description = "Template machines are only allowed to contain files in the 'machines' directory."
                raise ClanError(msg, description=description)


@dataclass
class CreateOptions:
    target: FlakeId
    src: FlakeId
    machine: InventoryMachine
    rename: str | None = None


@API.register
def create_machine(opts: CreateOptions) -> None:
    if not opts.target.is_local():
        msg = f"Clan {opts.target} is not a local clan."
        description = "Import machine only works on local clans"
        raise ClanError(msg, description=description)
    clan_dir = opts.target.path

    log.debug(f"Importing machine '{opts.machine.name}' from {opts.src}")

    if opts.machine.name == opts.rename:
        msg = "Rename option must be different from the template machine name"
        raise ClanError(msg)

    if opts.machine.name in list_nixos_machines(clan_dir) and not opts.rename:
        msg = f"{opts.machine.name} is already defined in {clan_dir}"
        description = (
            "Please add the --rename option to import the machine with a different name"
        )
        raise ClanError(msg, description=description)

    machine_name = opts.machine.name if not opts.rename else opts.rename
    dst = clan_dir / "machines" / machine_name

    # TODO: Move this into nix code
    hostname_regex = r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)$"
    if not re.match(hostname_regex, machine_name):
        msg = "Machine name must be a valid hostname"
        raise ClanError(msg, location="Create Machine")

    if dst.exists():
        msg = f"Machine {machine_name} already exists in {clan_dir}"
        description = (
            "Please delete the existing machine or import with a different name"
        )
        raise ClanError(msg, description=description)

    with TemporaryDirectory() as tmpdir:
        tmpdirp = Path(tmpdir)
        command = nix_command(
            [
                "flake",
                "init",
                "-t",
                f"{opts.src}#machineTemplates",
            ]
        )
        
        # Check if debug logging is enabled
        is_debug_enabled = log.isEnabledFor(logging.DEBUG)
        log_flag = Log.BOTH if is_debug_enabled else Log.NONE
        run(command, log=log_flag, cwd=tmpdirp)

        validate_directory(tmpdirp)

        src = tmpdirp / "machines" / opts.machine.name

        if (
            not (src / "configuration.nix").exists()
            and not (src / "inventory.json").exists()
        ):
            msg = f"Template machine '{opts.machine.name}' does not contain a configuration.nix or inventory.json"
            description = (
                "Template machine must contain a configuration.nix or inventory.json"
            )
            raise ClanError(msg, description=description)

        def log_copy(src: str, dst: str) -> None:
            relative_dst = dst.replace(f"{clan_dir}/", "")
            log.info(f"Add file: {relative_dst}")
            shutil.copy2(src, dst)

        shutil.copytree(src, dst, ignore_dangling_symlinks=True, copy_function=log_copy)

    run(git_command(clan_dir, "add", f"machines/{machine_name}"), cwd=clan_dir)

    full_inventory = load_inventory_eval(clan_dir)

    new_machine = InventoryMachine(name=machine_name, deploy=MachineDeploy())

    if (dst / "inventory.json").exists():
        # TODO: Implement inventory import
        msg = "Inventory import not implemented yet"
        raise NotImplementedError(msg)
        # inventory = load_inventory_json(clan_dir)

        # inventory.machines[machine_name] = Inventory_Machine(
        #     name=machine_name,
        #     deploy=MachineDeploy(targetHost=None),
        # )

    full_inventory.machines.update({new_machine.name: new_machine})
    set_inventory(full_inventory, clan_dir, "Imported machine from template")


def create_command(args: argparse.Namespace) -> None:

    if args.flake:
        target = args.flake
    else:
        tmp = get_clan_flake_toplevel_or_env()
        target = FlakeId(str(tmp)) if tmp else None

    if not target:
        msg = "No clan found."
        description = (
            "Run this command in a clan directory or specify the --flake option"
        )
        raise ClanError(msg, description=description)

    template_uri = FlakeId(str(clan_templates()))
    template_name = args.template_name if args.template_name else "new-machine"

    machine =  InventoryMachine(
            name=template_name,
            tags=args.tags,
            deploy=MachineDeploy(),
        )
    opts = CreateOptions(
        target=target,
        src=template_uri,
        machine=machine,
        rename=args.machine_name,
    )
    create_machine(
        opts
    )


def register_create_parser(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(func=create_command)
    parser.add_argument(
        "machine_name",
        type=str,
        help="The name of the machine to import",
    )
    parser.add_argument(
        "--tags",
        nargs="+",
        default=[],
        help="Tags to associate with the machine. Can be used to assign multiple machines to services.",
    )
    parser.add_argument(
        "--template-name",
        type=str,
        help="The name of the template machine to import",
    )
