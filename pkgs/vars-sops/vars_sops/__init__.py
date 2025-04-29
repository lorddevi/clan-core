import logging
from pathlib import Path

import click
# from clan_cli import custom_logger

from . import config

ROOT_LOG_NAME = "sops-vars"


@click.group(help="Manage vars backed by sops")
@click.option(
    "--directory",
    help="Root directory for your hierarchy of sops vars",
    default=".",
    show_default=True,
    type=click.types.Path(exists=True, file_okay=False, path_type=Path),
)
@click.pass_context
def main(ctx: click.Context, directory: Path) -> None:
    # custom_logger.setup_logging(logging.INFO, ROOT_LOG_NAME)
    logging.basicConfig()
    ctx.obj = config.Config(
        directory=directory,
        defaultGroups=[],
    )
