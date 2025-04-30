# Compatibility layer with the existing StoreBase interface (pre ADR-7).

import importlib

import vars_interface

from pathlib import Path
from typing import Iterable

from clan_cli.vars._types import StoreBase
from clan_cli.vars.generate import Generator
from clan_cli.vars.var import Var
from clan_lib.machines import machines


class SecretStore(StoreBase):  # Adapter/proxy to the ADR-7 store interface

    def __init__(self, machine: machines.Machine) -> None:
        self.machine = machine

        adr_7_config = machine.deployment["vars"]["adr-7"]["secretStore"]
        plugin = importlib.import_module(adr_7_config["pythonModule"]).Backend
        generators_by_name: dict[str, vars_interface.VarGenerator] = {}
        for generator in machine.vars_generators():
            files_by_name: dict[str, vars_interface.Var] = {}
            for var in generator.files:
                files_by_name[var.name] = vars_interface.Var(
                    id=var.id,
                    name=var.name,
                    secret=var.secret,
                    deploy=var.deploy,
                    owner=var.owner,
                    group=var.group,
                    mode=var.mode,
                    needed_for=var.needed_for,
                )
            generators_by_name[generator.name] = vars_interface.VarGenerator(
                name=generator.name,
                files=files_by_name,
                share=generator.share,
            )
        self._adr_7_impl: vars_interface.Backend = plugin.configure(
            adr_7_config["settings"],
            machine.name,
            generators_by_name,
        )

    @property
    def store_name(self) -> str:
        return self._adr_7_impl.backend_name

    def get(self, generator: Generator, name: str) -> bytes:
        return self._adr_7_impl.get(vars_interface.VarKey(generator.name, name))

    def _set(
        self,
        generator: Generator,
        var: Var,
        value: bytes,
    ) -> Path | None:
        self._adr_7_impl.set(vars_interface.VarKey(generator.name, var.name), value)

    def exists(self, generator: Generator, name: str) -> bool:
        return self._adr_7_impl.exists(vars_interface.VarKey(generator.name, name))

    @property
    def is_secret_store(self) -> bool:
        return True

    def health_check(
        self,
        generator: Generator | None = None,
        file_name: str | None = None,
    ) -> str | None:
        return None

    def fix(
        self,
        generator: Generator | None = None,
        file_name: str | None = None,
    ) -> None:
        return None

    def delete(self, generator: Generator, name: str) -> Iterable[Path]:
        self._adr_7_impl.delete(vars_interface.VarKey(generator.name, name))
        return []

    def delete_store(self) -> Iterable[Path]:
        self._adr_7_impl.delete_all()
        return []

    def populate_dir(self, output_dir: Path, phases: list[str]) -> None:
        pass

    def upload(self, phases: list[str]) -> None:
        pass
