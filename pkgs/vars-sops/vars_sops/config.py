from pathlib import Path
from typing import Any, NamedTuple, cast

import click


class Config(NamedTuple):
    directory: Path
    defaultGroups: list[str]


def from_context(ctx: click.Context) -> Config:
    return cast(Config, ctx.obj)


def from_dict(settings: dict[str, Any]) -> Config:
    return Config(**settings["sops"])
