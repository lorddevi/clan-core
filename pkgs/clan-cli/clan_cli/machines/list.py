import argparse
import logging

from clan_lib.flake import Flake
from clan_lib.machines.list import list_machines
from clan_lib.machines.machines import Machine

from clan_cli.completions import add_dynamic_completer, complete_tags

log = logging.getLogger(__name__)


def query_machines_by_tags(flake: Flake, tags: list[str]) -> dict[str, Machine]:
    """
    Query machines by their respective tags, if multiple tags are specified
    then only machines that have those respective tags specified will be listed.
    It is an intersection of the tags and machines.
    """
    machines = list_machines(flake)

    filtered_machines = {}
    for machine in machines.values():
        if all(tag in machine.tags for tag in tags):
            filtered_machines[machine.name] = machine

    return filtered_machines


def list_command(args: argparse.Namespace) -> None:
    flake: Flake = args.flake

    if args.tags:
        for name in query_machines_by_tags(flake, args.tags):
            print(name)
    else:
        for name in list_machines(flake):
            print(name)


def register_list_parser(parser: argparse.ArgumentParser) -> None:
    tag_parser = parser.add_argument(
        "--tags",
        nargs="+",
        default=[],
        help="Tags that machines should be queried for. Multiple tags will intersect.",
    )
    add_dynamic_completer(tag_parser, complete_tags)
    parser.set_defaults(func=list_command)
