import dataclasses
import enum
from typing import NamedTuple


class AccountType(enum.Enum):
    USER = enum.auto()
    MACHINE = enum.auto()


class Account(NamedTuple):
    name: str
    type: AccountType


class Group(NamedTuple):
    name: str
    members: set[Account]


class KeyType(enum.Enum):
    AGE = enum.auto()
    PGP = enum.auto()

    # Récuperer l'implémentation existante


@dataclasses.dataclass(frozen=True, order=True)
class PublicKey:
    type: KeyType
    key: str
    # Two keys are considered equal even
    # if they don't have the same username:
    owner: Account = dataclasses.field(compare=False)
