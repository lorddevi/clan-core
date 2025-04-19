from typing import Any

from . import (
    config,
    interface,
)


class MachineSecrets(interface.MachineSecrets):
    def __init__(
        self,
        cfg: config.Config,
        machine: str,
        generators_by_name: dict[str, interface.VarGenerator],
    ) -> None:
        self.cfg = cfg
        self.machine = machine
        self.generators = generators_by_name

    @classmethod
    def configure(
        cls,
        settings: dict[str, Any],
        machine: str,
        generators_by_name: dict[str, interface.VarGenerator],
    ) -> "MachineSecrets":
        return cls(config.from_dict(settings), machine, generators_by_name)

    @property
    def backend_name(self) -> str:
        return "sops-vars"
