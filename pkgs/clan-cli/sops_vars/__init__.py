import click
import logging

from clan_cli import custom_logger


@click.group(help="Manage vars backed by sops")
def main() -> None:
    custom_logger.setup_logging(logging.INFO, root_log_name="sops-vars")
