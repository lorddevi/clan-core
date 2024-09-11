# DON NOT EDIT THIS FILE MANUALLY. IT IS GENERATED.
#
# ruff: noqa: N815
# ruff: noqa: N806
# ruff: noqa: F401
# fmt: off
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class AttrsofSubmoduleOption:
    child: str


@dataclass
class Config:
    child: str


@dataclass
class Root:
    config: Config
    attrsofSubmoduleOption: dict[str, AttrsofSubmoduleOption] = field(default_factory = dict)
