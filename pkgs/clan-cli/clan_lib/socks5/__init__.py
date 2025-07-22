#!/usr/bin/env python3

import socket
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from clan_lib.errors import ClanError


class Socks5Error(ClanError):
    def __init__(self, msg: str) -> None:
        super().__init__(msg)


class Socks5HandshakeError(Socks5Error):
    def __init__(self, msg: str) -> None:
        super().__init__(msg)


class Socks5ConnectionError(Socks5Error):
    def __init__(self, msg: str) -> None:
        super().__init__(msg)


@dataclass(frozen=True)
class SocketAddress:
    port: int
    host: str = "localhost"


@dataclass(frozen=True)
class Socks5Proxy:
    proxy: SocketAddress
    cmd_wrapper: list[str] | None = None


@contextmanager
def connect_socks5(
    proxy: SocketAddress, target: SocketAddress, timeout: float | None = None
) -> Iterator[socket.socket]:
    """
    Context manager that connects to a host through a SOCKS5 proxy using the standard library.

    Args:
        proxy: SOCKS5 proxy address
        target: Target address to connect to through the proxy
        timeout: Optional socket timeout in seconds

    Yields:
        socket.socket: A socket connected to the target address via SOCKS5 proxy.

    Raises:
        Socks5Error: If the socks5 handshake fails
        Socks5ConnectionError: If the SOCKS5 proxy connection fails
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if timeout is not None:
        sock.settimeout(timeout)

    try:
        # 1. Create a socket to the SOCKS proxy
        sock.connect((proxy.host, proxy.port))
    except ConnectionRefusedError as ex:
        msg = f"Failed to connect to SOCKS5 proxy at {proxy.host}:{proxy.port}: {ex}"
        raise Socks5ConnectionError(msg) from ex

    # 2. SOCKS5 handshake
    sock.sendall(
        b"\x05\x01\x00"
    )  # SOCKS version (0x05), number of authentication methods (0x01), no-authentication (0x00)
    response = sock.recv(2)

    # Validate the SOCKS5 handshake response
    if response != b"\x05\x00":  # SOCKS version = 0x05, no-authentication = 0x00
        msg = f"SOCKS5 handshake failed, unexpected response: {response.hex()}"
        raise Socks5HandshakeError(msg)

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
        raise Socks5HandshakeError(msg)

    try:
        yield sock
    finally:
        sock.close()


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


def check_ssh_service_via_socks5(
    proxy: SocketAddress, target: SocketAddress, timeout: float = 5.0
) -> None:
    """
    Test if SSH service is reachable through a SOCKS5 proxy by connecting and reading the SSH banner.

    This is more efficient than HTTP-based detection since SSH servers send a banner
    immediately upon connection (e.g., "SSH-2.0-OpenSSH_8.9p1").

    Args:
        proxy: SOCKS5 proxy address
        target: Target SSH server address
        timeout: Socket timeout in seconds

    Returns:
        bool: True if SSH service is detected, False otherwise
    """
    with connect_socks5(proxy=proxy, target=target, timeout=timeout) as sock:
        # SSH servers send a banner immediately upon connection
        # Read the initial response (SSH banner)
        banner = sock.recv(1024).decode("utf-8", errors="ignore")

        # Check if it's an SSH banner (starts with "SSH-")
        if banner.startswith("SSH-"):
            return
        msg = "SSH service not detected in the banner"
        raise Socks5Error(msg)


def urlopen_via_socks5(
    url: str, proxy: SocketAddress, timeout: float | None = None
) -> bytes:
    """
    Simple function to fetch content from a URL via SOCKS5 proxy.

    Performs a basic HTTP GET request through the SOCKS5 proxy and returns the response body.

    Args:
        url: The URL to fetch
        proxy: SOCKS5 proxy address
        timeout: Optional timeout in seconds

    Returns:
        bytes: The response content

    Raises:
        Socks5Error: If connection or HTTP request fails

    Example:
        ```python
        proxy = SocketAddress(host="localhost", port=9050)
        content = urlopen_via_socks5("http://example.onion", proxy)
        print(content.decode('utf-8'))
        ```
    """
    import ssl
    from urllib.parse import urlparse

    # Parse URL
    parsed = urlparse(url)
    scheme = parsed.scheme or "http"
    host = parsed.hostname or ""
    port = parsed.port or (443 if scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query

    target = SocketAddress(host=host, port=port)

    with connect_socks5(proxy=proxy, target=target, timeout=timeout) as sock:
        # Wrap with SSL if HTTPS
        if scheme == "https":
            context = ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=host)

        # Send HTTP GET request
        request = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n"
        sock.sendall(request.encode("utf-8"))

        # Read response
        response = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk

        # Split headers and body
        if b"\r\n\r\n" in response:
            header_end = response.index(b"\r\n\r\n")
            headers = response[:header_end].decode("utf-8", errors="replace")
            body = response[header_end + 4 :]

            # Check status code
            status_line = headers.split("\r\n")[0]
            if len(status_line.split()) >= 2:
                status_code = int(status_line.split()[1])
                if status_code >= 400:
                    msg = f"HTTP {status_code} error: {status_line}"
                    raise Socks5Error(msg)

            return body
        msg = "Invalid HTTP response - no headers found"
        raise Socks5Error(msg)
