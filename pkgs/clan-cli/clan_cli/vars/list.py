import argparse
import logging

from clan_cli.completions import add_dynamic_completer, complete_machines
from clan_lib.api import API
from clan_lib.errors import ClanError
from clan_lib.flake import Flake
from clan_lib.machines.machines import Machine

from ._types import GeneratorUpdate
from .generate import Generator, Prompt, Var, execute_generator

log = logging.getLogger(__name__)


@API.register
def get_vars(
    base_dir: str, machine_name: str, *, nix_options: list[str] | None
) -> list[Var]:
    machine = Machine(name=machine_name, flake=Flake(base_dir))
    pub_store = machine.public_vars_store(nix_options=nix_options)
    sec_store = machine.secret_vars_store(nix_options=nix_options)
    all_vars = []
    for generator in machine.vars_generators(nix_options=nix_options):
        for var in generator.files:
            if var.secret:
                var.store(sec_store)
            else:
                var.store(pub_store)
            var.generator(generator)
            all_vars.append(var)
    return all_vars


def _get_previous_value(
    machine: Machine,
    generator: Generator,
    prompt: Prompt,
    *,
    nix_options: list[str] | None,
) -> str | None:
    if not prompt.persist:
        return None

    pub_store = machine.public_vars_store(nix_options=nix_options)
    if pub_store.exists(generator, prompt.name):
        return pub_store.get(generator, prompt.name, nix_options=nix_options).decode()
    sec_store = machine.secret_vars_store(nix_options=nix_options)
    if sec_store.exists(generator, prompt.name):
        return sec_store.get(generator, prompt.name, nix_options=nix_options).decode()
    return None


@API.register
def get_generators(
    base_dir: str, machine_name: str, *, nix_options: list[str] | None
) -> list[Generator]:
    machine = Machine(name=machine_name, flake=Flake(base_dir))
    generators: list[Generator] = machine.vars_generators(nix_options=nix_options)
    for generator in generators:
        for prompt in generator.prompts:
            prompt.previous_value = _get_previous_value(
                machine, generator, prompt, nix_options=nix_options
            )
    return generators


# TODO: Ensure generator dependencies are met (executed in correct order etc.)
# TODO: for missing prompts, default to existing values
# TODO: raise error if mandatory prompt not provided
@API.register
def set_prompts(
    base_dir: str,
    machine_name: str,
    updates: list[GeneratorUpdate],
    nix_options: list[str] | None,
) -> None:
    machine = Machine(name=machine_name, flake=Flake(base_dir))
    for update in updates:
        for generator in machine.vars_generators(nix_options=nix_options):
            if generator.name == update.generator:
                break
        else:
            msg = f"Generator '{update.generator}' not found in machine {machine.name}"
            raise ClanError(msg)
        execute_generator(
            machine,
            generator,
            secret_vars_store=machine.secret_vars_store(nix_options=nix_options),
            public_vars_store=machine.public_vars_store(nix_options=nix_options),
            prompt_values=update.prompt_values,
            nix_options=nix_options,
        )


def stringify_vars(_vars: list[Var]) -> str:
    return "\n".join([str(var) for var in _vars])


def stringify_all_vars(machine: Machine, *, nix_options: list[str] | None) -> str:
    return stringify_vars(
        get_vars(str(machine.flake), machine.name, nix_options=nix_options)
    )


def list_command(args: argparse.Namespace) -> None:
    machine = Machine(name=args.machine, flake=args.flake)
    print(stringify_all_vars(machine, nix_options=args.option))


def register_list_parser(parser: argparse.ArgumentParser) -> None:
    machines_arg = parser.add_argument(
        "machine",
        help="The machine to print vars for",
    )
    add_dynamic_completer(machines_arg, complete_machines)

    parser.set_defaults(func=list_command)
