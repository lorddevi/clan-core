#!/usr/bin/env python3

import argparse
import contextlib
import logging
import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from subprocess import Popen

from clan_lib.errors import ClanError
from clan_lib.nix import nix_shell
from clan_lib.ssh.socks5 import (
    SocketAddress,
    Socks5ConnectionError,
    Socks5Error,
    connect_socks5,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TorTarget:
    onion: str
    port: int
    socks_host: str = "localhost"
    socks_port: int = 9050


def connect_to_tor_socks(sock: socket.socket, target: TorTarget) -> socket.socket:
    """
    Connects to a .onion host through Tor's SOCKS5 proxy using the standard library.

    Args:
        target (TorTarget): An object containing the .onion address, port, proxy host, and proxy port.

    Returns:
        socket.socket: A socket connected to the .onion address via Tor.
    """
    # Convert TorTarget to SocketAddress objects
    proxy = SocketAddress(host=target.socks_host, port=target.socks_port)
    socket_target = SocketAddress(host=target.onion, port=target.port)

    try:
        from clan_lib.ssh.socks5 import Socks5Error

        return connect_socks5(sock, proxy=proxy, target=socket_target)
    except Socks5Error as ex:
        # Check if it's a connection error specific to .onion addresses
        if "Host unreachable" in str(ex) or "Network unreachable" in str(ex):
            msg = f".onion address not reachable: {target.onion}"
            raise ClanError(msg) from ex
        raise ClanError(str(ex)) from ex


def fetch_onion_content(target: TorTarget) -> str:
    """
    Fetches the HTTP response from a .onion service through a Tor SOCKS5 proxy.

    Args:
        target (TorTarget): An object containing the .onion address, port, proxy host, and proxy port.

    Returns:
        str: The HTTP response text, or an error message if something goes wrong.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        # Connect to the .onion service via the SOCKS proxy
        sock = connect_to_tor_socks(sock, target)

        # 1. Send an HTTP GET request
        request = f"GET / HTTP/1.1\r\nHost: {target.onion}\r\nConnection: close\r\n\r\n"
        sock.sendall(request.encode("utf-8"))

        # 2. Read the HTTP response
        response = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk

        return response.decode("utf-8", errors="replace")


def is_tor_running(socks_address: str = "localhost", socks_port: int = 9050) -> bool:
    """Checks if Tor is online."""
    try:
        tor_online_test(socks_address=socks_address, socks_port=socks_port)
    except ClanError:
        log.warning("Tor socks proxy is not running or reachable.")
        return False
    else:
        return True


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


def tor_online_test(socks_address: str = "localhost", socks_port: int = 9050) -> bool:
    """
    Tests if Tor is online by attempting to fetch content from a known .onion service.
    Returns True if successful, False otherwise.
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
        with contextlib.suppress(Socks5ConnectionError):
            response = fetch_onion_content(
                TorTarget(
                    onion=target.onion,
                    port=target.port,
                    socks_host=socks_address,
                    socks_port=socks_port,
                )
            )
            if target.expected_content in response.lower():
                return True

    return False


def ssh_tor_reachable(target: TorTarget) -> bool:
    """
    Tests if SSH is reachable via Tor by attempting to connect to a known .onion service.
    Returns True if successful, False otherwise.
    """
    try:
        response = fetch_onion_content(target)
    except ClanError:
        return False
    else:
        return "SSH-" in response


def main() -> None:
    """
    Main function to handle command-line arguments and execute the script.
    """
    parser = argparse.ArgumentParser(
        description="Interact with a .onion service through Tor SOCKS5 proxy."
    )
    parser.add_argument(
        "onion_url", type=str, help=".onion URL to connect to (e.g., 'example.onion')"
    )
    parser.add_argument(
        "--port", type=int, help="Port to connect to on the .onion URL (default: 80)"
    )
    parser.add_argument(
        "--proxy-host",
        type=str,
        default="127.0.0.1",
        help="Address of the Tor SOCKS5 proxy (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--proxy-port",
        type=int,
        default=9050,
        help="Port of the Tor SOCKS5 proxy (default: 9050)",
    )
    parser.add_argument(
        "--ssh-tor-reachable",
        action="store_true",
        help="Test if SSH is reachable via Tor",
    )

    args = parser.parse_args()
    default_port = 22 if args.ssh_tor_reachable else 80

    # Create a TorTarget instance
    target = TorTarget(
        onion=args.onion_url,
        port=args.port or default_port,
        socks_host=args.proxy_host,
        socks_port=args.proxy_port,
    )

    if args.ssh_tor_reachable:
        print(f"Testing if SSH is reachable via Tor for {target.onion}...")
        reachable = ssh_tor_reachable(target)
        print(f"SSH is {'reachable' if reachable else 'not reachable'} via Tor.")
        return

    print(
        f"Connecting to {target.onion} on port {target.port} via proxy {target.socks_host}:{target.socks_port}..."
    )
    try:
        response = fetch_onion_content(target)
        print("Response:")
        print(response)
    except Socks5Error:
        log.error("Failed to connect to the Tor SOCKS proxy.")
        log.error(
            "Is Tor running? If not, you can start it by running 'tor' in a nix-shell."
        )
    except ClanError:
        log.error("The onion address is not reachable via Tor.")


if __name__ == "__main__":
    main()
