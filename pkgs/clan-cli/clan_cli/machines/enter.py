import argparse
import json
import logging
import os
import re
import shlex
import sys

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
from clan_cli.nix import nix_command, nix_metadata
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



def enter_machine(flake: FlakeId) -> None:

    create_opts = CreateOptions(machine = InventoryMachine(), clan_dir = flake )
    create_machine(create_opts)

    # host = machine.build_host
    # generate_facts([machine], service=None, regenerate=False)
    # generate_vars([machine], generator_name=None, regenerate=False)
    #
    # upload_secrets(machine)
    # upload_secret_vars(machine)
    #
    #
    #
    # str(machine.flake.path)
    #
    # flake_data = nix_metadata(flake_url)
    # has_path_inputs = any(
    #     is_local_input(node) for node in flake_data["locks"]["nodes"].values()
    # )
    #
    # return flake_data["path"]
    #
    # # Slow path: we need to upload all sources to the remote machine
    # cmd = nix_command(
    #     [
    #         "flake",
    #         "archive",
    #         "--to",
    #         f"ssh://{host.target}",
    #         "--json",
    #         flake_url,
    #     ]
    # )
    # proc = run(cmd, RunOpts(env=env, error_msg="failed to upload sources"))
    #
    # try:
    #     return json.loads(proc.stdout)["path"]
    # except (json.JSONDecodeError, OSError) as e:
    #     msg = f"failed to parse output of {shlex.join(cmd)}: {e}\nGot: {proc.stdout}"
    #     raise ClanError(msg) from e
    #
    #
    # path = upload_sources(
    #     machine=machine,
    # )
    #
    # nix_options = [
    #     "--show-trace",
    #     "--fast",
    #     "--option",
    #     "keep-going",
    #     "true",
    #     "--option",
    #     "accept-flake-config",
    #     "true",
    #     "-L",
    #     "--build-host",
    #     "",
    #     *machine.nix_options,
    #     "--flake",
    #     f"{path}#{machine.name}",
    # ]
    # switch_cmd = ["nixos-rebuild", "switch", *nix_options]
    # test_cmd = ["nixos-rebuild", "test", *nix_options]
    #
    # target_host: Host | None = host.meta.get("target_host")
    # if target_host:
    #     switch_cmd.extend(["--target-host", target_host.target])
    #     test_cmd.extend(["--target-host", target_host.target])
    #
    # env = host.nix_ssh_env(None)
    # ret = host.run(
    #     switch_cmd,
    #     RunOpts(check=False, msg_color=MsgColor(stderr=AnsiColor.DEFAULT)),
    #     extra_env=env,
    # )
    #
    # if is_async_cancelled():
    #     return
    #
    # # if the machine is mobile, we retry to deploy with the mobile workaround method
    # is_mobile = machine.deployment.get("nixosMobileWorkaround", False)
    # if is_mobile and ret.returncode != 0:
    #     machine.info(
    #         "Mobile machine detected, applying workaround deployment method"
    #     )
    #     ret = host.run(
    #         test_cmd,
    #         RunOpts(msg_color=MsgColor(stderr=AnsiColor.DEFAULT)),
    #         extra_env=env,
    #     )
    #
    # # retry nixos-rebuild switch if the first attempt failed
    # elif ret.returncode != 0:
    #     ret = host.run(
    #         switch_cmd,
    #         RunOpts(msg_color=MsgColor(stderr=AnsiColor.DEFAULT)),
    #         extra_env=env,
    #     )
    #


def enter_command(args: argparse.Namespace) -> None:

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
    create_machine(opts, commit=False)


def register_enter_parser(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(func=enter_command)
