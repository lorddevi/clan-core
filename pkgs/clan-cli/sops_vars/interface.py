# This module is meant to be part of some other package
# shared by clan and the ADR-7 plugins.
#
# We might define some exceptions here too.

import abc
import dataclasses
import enum
from typing import Any, NamedTuple


@dataclasses.dataclass(frozen=True)
class Var:
    id: str
    name: str
    secret: bool = True
    deploy: bool = False
    owner: str = "root"
    group: str = "root"
    mode: int = 0o400
    needed_for: str = "services"


@dataclasses.dataclass(frozen=True)
class VarGenerator:
    name: str
    files: dict[str, Var] = dataclasses.field(default_factory=dict)
    share: bool = False


class VarKey(NamedTuple):
    generator_name: str
    var_name: str


class UpdateStatus(enum.Enum):
    CREATED = enum.auto()
    UPDATED = enum.auto()
    NO_CHANGES = enum.auto()


class MachineSecrets(abc.ABC):
    @classmethod
    @abc.abstractmethod
    def configure(
        cls,
        settings: dict[str, Any],
        machine: str,
        generators_by_name: dict[str, VarGenerator],
    ) -> "MachineSecrets":
        pass

    @property
    @abc.abstractmethod
    def backend_name(self) -> str:
        pass

    @abc.abstractmethod
    def exists(self, var_key: VarKey) -> bool:
        pass

    @abc.abstractmethod
    def get(self, var_key: VarKey) -> bytes:
        pass

    @abc.abstractmethod
    def set(self, var_key: VarKey, value: bytes) -> UpdateStatus:
        pass

    @abc.abstractmethod
    def delete(self, var_key: VarKey) -> None:
        pass

    @abc.abstractmethod
    def delete_all(self) -> None:
        pass
