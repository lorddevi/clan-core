from __future__ import annotations

import vars_interface

from typing import Any

from . import (
    config,
)


class Backend(vars_interface.Backend):
    def __init__(
        self,
        cfg: config.Config,
        machine: str,
        generators_by_name: dict[str, vars_interface.VarGenerator],
    ) -> None:
        self.cfg = cfg
        self.machine = machine
        self.generators = generators_by_name

    @classmethod
    def configure(
        cls,
        settings: dict[str, Any],
        machine: str,
        generators_by_name: dict[str, vars_interface.VarGenerator],
    ) -> vars_interface.Backend:
        return cls(config.from_dict(settings), machine, generators_by_name)

    @property
    def backend_name(self) -> str:
        return "sops-vars"
