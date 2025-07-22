import logging
import socket
import time
from dataclasses import dataclass

from clan_lib.api import API
from clan_lib.cmd import ClanCmdError, ClanCmdTimeoutError, RunOpts
from clan_lib.errors import ClanError  # Assuming these are available
from clan_lib.socks5 import SocketAddress
from clan_lib.ssh.remote import Remote

cmdlog = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConnectionOptions:
    timeout: int = 5
    total_duration: float = 15.0
    fast_fail_threshold: float = 0.5
    fast_retry_interval: float = 0.5
    slow_retry_interval: float = 5.0


@API.register
def check_machine_ssh_login(
    remote: Remote, opts: ConnectionOptions | None = None
) -> None:
    """Checks if a remote machine is reachable via SSH by attempting to run a simple command.
    Args:
        remote (Remote): The remote host to check for SSH login.
        opts (ConnectionOptions, optional): Connection options such as timeout and number of retries.
            If not provided, default values are used.
    Usage:
        result = check_machine_ssh_login(remote)
        if result.ok:
            print("SSH login successful")
        else:
            print(f"SSH login failed: {result.reason}")
    Raises:
        ClanError: If the SSH login fails after the specified number of retries.
    """
    if opts is None:
        opts = ConnectionOptions()

    start_total = time.time()
    attempt = 0
    while time.time() - start_total < opts.total_duration:
        attempt += 1
        start_attempt = time.time()
        with remote.ssh_control_master() as ssh:
            try:
                res = ssh.run(
                    ["true"],
                    RunOpts(timeout=opts.timeout, needs_user_terminal=True),
                )
                return
            except ClanCmdTimeoutError:
                elapsed = time.time() - start_attempt
                retry_interval = calculate_retry_interval(elapsed, opts)

                if should_retry(start_total, retry_interval, opts):
                    cmdlog.debug(
                        f"SSH login attempt {attempt} failed ({elapsed:.2f}s), retrying in {retry_interval}s..."
                    )
                    time.sleep(retry_interval)
                else:
                    break
            except ClanCmdError as e:
                if "Host key verification failed." in e.cmd.stderr:
                    raise ClanError(res.stderr.strip()) from e
                # For other errors, use same adaptive retry logic
                elapsed = time.time() - start_attempt
                retry_interval = calculate_retry_interval(elapsed, opts)

                if should_retry(start_total, retry_interval, opts):
                    cmdlog.debug(
                        f"SSH login attempt {attempt} failed ({elapsed:.2f}s), retrying in {retry_interval}s..."
                    )
                    time.sleep(retry_interval)
                else:
                    break

    msg = f"failed after {opts.total_duration}s"
    raise ClanError(msg)


@API.register
def check_machine_ssh_reachable(
    remote: Remote, opts: ConnectionOptions | None = None
) -> None:
    """
    Checks if a remote machine is reachable via SSH by attempting to open a TCP connection
    to the specified address and port.
    Args:
        remote (Remote): The remote host to check for SSH reachability.
        opts (ConnectionOptions, optional): Connection options such as timeout and number of retries.
            If not provided, default values are used.
    Returns:
        CheckResult: An object indicating whether the SSH port is reachable (`ok=True`) or not (`ok=False`),
        and a reason if the check failed.
    Usage:
        result = check_machine_ssh_reachable(remote)
        if result.ok:
            print("SSH port is reachable")
            print(f"SSH port is not reachable: {result.reason}")
    """
    if opts is None:
        opts = ConnectionOptions()

    cmdlog.debug(
        f"Checking SSH reachability for {remote.target} on port {remote.port or 22}",
    )

    # If using SOCKS5 proxy, check via SOCKS5 proxy
    if remote.socks5:
        from clan_lib.socks5 import Socks5Error

        start_total = time.time()
        attempt = 0
        while time.time() - start_total < opts.total_duration:
            attempt += 1
            start_attempt = time.time()
            try:
                from clan_lib.socks5 import connect_socks5

                target = SocketAddress(host=remote.address, port=remote.port or 22)
                with connect_socks5(
                    proxy=remote.socks5.proxy, target=target, timeout=opts.timeout
                ) as sock:
                    check_ssh_banner(sock)
                    return
            except (Socks5Error, OSError, TimeoutError) as e:
                elapsed = time.time() - start_attempt
                retry_interval = calculate_retry_interval(elapsed, opts)

                cmdlog.debug(
                    f"SOCKS5 connection attempt {attempt} failed ({elapsed:.2f}s): {e}"
                )

                if should_retry(start_total, retry_interval, opts):
                    cmdlog.debug(f"Retrying in {retry_interval}s...")
                    time.sleep(retry_interval)
                else:
                    break
        msg = f"failed after {opts.total_duration}s via SOCKS5"
        raise ClanError(msg)

    # Regular direct connection
    address_family = socket.AF_INET6 if remote.is_ipv6() else socket.AF_INET
    start_total = time.time()
    attempt = 0
    while time.time() - start_total < opts.total_duration:
        attempt += 1
        start_attempt = time.time()
        with socket.socket(address_family, socket.SOCK_STREAM) as sock:
            sock.settimeout(opts.timeout)
            try:
                sock.connect((remote.address, remote.port or 22))
                check_ssh_banner(sock)
                return
            except (TimeoutError, OSError) as e:
                elapsed = time.time() - start_attempt
                retry_interval = calculate_retry_interval(elapsed, opts)

                cmdlog.debug(
                    f"Connection attempt {attempt} failed ({elapsed:.2f}s): {e}"
                )

                if should_retry(start_total, retry_interval, opts):
                    cmdlog.debug(f"Retrying in {retry_interval}s...")
                    time.sleep(retry_interval)
                else:
                    break

    msg = f"failed after {opts.total_duration}s"
    raise ClanError(msg)


def calculate_retry_interval(elapsed: float, opts: ConnectionOptions) -> float:
    """Calculate adaptive retry interval based on how fast the connection failed."""
    if elapsed < opts.fast_fail_threshold:
        return opts.fast_retry_interval
    return min(opts.slow_retry_interval, opts.timeout)


def should_retry(
    start_total: float, retry_interval: float, opts: ConnectionOptions
) -> bool:
    """Check if there's enough time left for another retry."""
    return time.time() - start_total + retry_interval < opts.total_duration


def check_ssh_banner(sock: socket.socket) -> None:
    # SSH servers send a banner immediately upon connection
    # Read the initial response (SSH banner)
    banner = sock.recv(1024).decode("utf-8", errors="ignore")

    if banner.startswith("SSH-"):
        return
    msg = "Port is open but it doesn't look like an SSH service"
    raise ClanError(msg)
