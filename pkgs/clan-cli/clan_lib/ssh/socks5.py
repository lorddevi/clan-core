#!/usr/bin/env python3

import socket
import struct
from dataclasses import dataclass

from clan_lib.errors import ClanError


class Socks5Error(ClanError):
    def __init__(self, msg: str) -> None:
        super().__init__(msg)


class Socks5ConnectionError(ClanError):
    def __init__(self, msg: str) -> None:
        super().__init__(msg)


@dataclass(frozen=True)
class SocketAddress:
    port: int
    host: str


def connect_socks5(
    sock: socket.socket, proxy: SocketAddress, target: SocketAddress
) -> socket.socket:
    """
    Connects to a host through a SOCKS5 proxy using the standard library.

    Args:
        sock: The socket to use for the connection
        target: An object containing the target address, port, proxy host, and proxy port.

    Returns:
        socket.socket: A socket connected to the target address via SOCKS5 proxy.

    Raises:
        Socks5Error: If the connection or handshake fails
    """

    try:
        # 1. Create a socket to the SOCKS proxy
        sock.connect((proxy.host, proxy.port))
    except ConnectionRefusedError as ex:
        msg = f"Failed to connect to SOCKS5 proxy at {proxy.host}:{proxy.port}: {ex}"
        raise Socks5Error(msg) from ex

    # 2. SOCKS5 handshake
    sock.sendall(
        b"\x05\x01\x00"
    )  # SOCKS version (0x05), number of authentication methods (0x01), no-authentication (0x00)
    response = sock.recv(2)

    # Validate the SOCKS5 handshake response
    if response != b"\x05\x00":  # SOCKS version = 0x05, no-authentication = 0x00
        msg = f"SOCKS5 handshake failed, unexpected response: {response.hex()}"
        raise Socks5Error(msg)

    # 3. Connection request
    # Determine address type
    if _is_ipv4(target.host):
        # IPv4 address
        address_type = b"\x01"
        address_bytes = socket.inet_aton(target.host)
    elif _is_ipv6(target.host):
        # IPv6 address
        address_type = b"\x04"
        address_bytes = socket.inet_pton(socket.AF_INET6, target.host)
    else:
        # Domain name
        address_type = b"\x03"
        address_bytes = bytes([len(target.host)]) + target.host.encode("utf-8")

    request = (
        b"\x05\x01\x00"  # SOCKS version, connect command, reserved
        + address_type
        + address_bytes
        + struct.pack(">H", target.port)  # Add destination port in network byte order
    )
    sock.sendall(request)

    # Read the connection request response
    response = sock.recv(10)
    if response[1] != 0x00:  # 0x00 indicates success
        error_messages = {
            0x01: "General SOCKS server failure",
            0x02: "Connection not allowed by ruleset",
            0x03: "Network unreachable",
            0x04: "Host unreachable",
            0x05: "Connection refused",
            0x06: "TTL expired",
            0x07: "Command not supported",
            0x08: "Address type not supported",
        }
        error_code = response[1]
        error_msg = error_messages.get(error_code, f"Unknown error code: {error_code}")
        msg = f"SOCKS5 connection failed: {error_msg}"
        raise Socks5Error(msg)

    return sock


def _is_ipv4(address: str) -> bool:
    """Check if the address is a valid IPv4 address."""
    try:
        socket.inet_aton(address)
        return True
    except OSError:
        return False


def _is_ipv6(address: str) -> bool:
    """Check if the address is a valid IPv6 address."""
    try:
        socket.inet_pton(socket.AF_INET6, address)
        return True
    except OSError:
        return False
