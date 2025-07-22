#!/usr/bin/env python3

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from subprocess import Popen

from clan_lib.errors import ClanError
from clan_lib.nix import nix_shell
from clan_lib.socks5 import SocketAddress

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TorTarget:
    onion: str
    port: int


def fetch_onion_content(target: TorTarget, proxy: SocketAddress) -> str:
    """
    Fetches the HTTP response from a .onion service through a Tor SOCKS5 proxy.

    Uses urllib integration for proper HTTP handling including redirects, encoding, etc.

    Args:
        target: TorTarget containing the .onion address and port
        proxy: SocketAddress of the SOCKS5 proxy

    Returns:
        str: The HTTP response text.
    """
    from clan_lib.socks5 import urlopen_via_socks5

    # Build the URL
    scheme = "https" if target.port == 443 else "http"
    url = f"{scheme}://{target.onion}:{target.port}/"

    content = urlopen_via_socks5(url, proxy, timeout=10.0)
    return content.decode("utf-8", errors="replace")


def is_tor_running(proxy: SocketAddress | None = None) -> bool:
    """Checks if Tor is online."""
    if proxy is None:
        proxy = SocketAddress(host="localhost", port=9050)
    try:
        tor_online_test(proxy)
    except ClanError as err:
        log.debug(f"Tor is not running: {err}")
        return False

    return True


# TODO: Move this to network technology tor module
@contextmanager
def spawn_tor() -> Iterator[None]:
    """
    Spawns a Tor process using `nix-shell` if Tor is not already running.
    """

    # Check if Tor is already running
    if is_tor_running():
        log.info("Tor is running")
        return
    cmd_args = ["tor", "--HardwareAccel", "1"]
    packages = ["tor"]
    cmd = nix_shell(packages, cmd_args)
    process = Popen(cmd)
    try:
        while not is_tor_running():
            log.debug("Waiting for Tor to start...")
            time.sleep(0.2)
        log.info("Tor is now running")
        yield
    finally:
        log.info("Terminating Tor process...")
        process.terminate()
        process.wait()
        log.info("Tor process terminated")


@dataclass(frozen=True)
class TorCheck:
    onion: str
    expected_content: str
    port: int = 80


def tor_online_test(proxy: SocketAddress) -> None:
    """
    Tests if Tor is online by attempting to fetch content from a known .onion service.
    """
    targets = [
        TorCheck(
            onion="2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion",
            expected_content="tor",
        ),
        TorCheck(
            onion="duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion",
            expected_content="duckduckgo",
        ),
    ]

    for target in targets:
        tor_target = TorTarget(onion=target.onion, port=target.port)
        response = fetch_onion_content(tor_target, proxy)
        if target.expected_content in response.lower():
            return

    msg = "Tor is not online or the expected content was not found."
    raise ClanError(msg)
