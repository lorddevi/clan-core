import logging
import time
from dataclasses import dataclass

from clan_lib.api import API
from clan_lib.cmd import ClanCmdError, ClanCmdTimeoutError, Log, RunOpts, run
from clan_lib.errors import ClanError  # Assuming these are available
from clan_lib.ssh.remote import Remote

cmdlog = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConnectionOptions:
    timeout: int = 20


@API.register
def check_machine_ssh_login(
    remote: Remote, opts: ConnectionOptions | None = None
) -> None:
    """Checks if a remote machine is reachable via SSH by attempting to run a simple command.
    Args:
        remote (Remote): The remote host to check for SSH login.
        opts (ConnectionOptions, optional): Connection options such as timeout.
            If not provided, default values are used.
    Usage:
        result = check_machine_ssh_login(remote)
        if result.ok:
            print("SSH login successful")
        else:
            print(f"SSH login failed: {result.reason}")
    Raises:
        ClanError: If the SSH login fails.
    """
    if opts is None:
        opts = ConnectionOptions()

    with remote.host_connection() as ssh:
        try:
            ssh.run(
                ["true"],
                RunOpts(
                    timeout=opts.timeout,
                    needs_user_terminal=True,
                ),
                quiet=True,  # Suppress "$ true" output for connectivity test
            )
            return
        except ClanCmdTimeoutError as e:
            msg = f"SSH login timeout after {opts.timeout}s"
            raise ClanError(msg) from e
        except ClanCmdError as e:
            if "Host key verification failed." in e.cmd.stderr:
                raise ClanError(e.cmd.stderr.strip()) from e
            msg = f"SSH login failed: {e}"
            raise ClanError(msg) from e


@API.register
def check_machine_ssh_reachable(
    remote: Remote, opts: ConnectionOptions | None = None
) -> None:
    """
    Checks if a remote machine is reachable via SSH by attempting to open a TCP connection
    to the specified address and port.
    Args:
        remote (Remote): The remote host to check for SSH reachability.
        opts (ConnectionOptions, optional): Connection options such as timeout.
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

    # Use ssh with ProxyCommand to check through SOCKS5
    cmd = [
        "ssh",
    ]

    # If using SOCKS5 proxy, add ProxyCommand
    if remote.socks_port:
        cmd.extend(
            [
                "-o",
                f"ProxyCommand=nc -X 5 -x localhost:{remote.socks_port} %h %p",
            ]
        )

    cmd.extend(
        [
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=/dev/null",
            "-o",
            "LogLevel=ERROR",  # Suppress "Warning: Permanently added..." messages
            "-o",
            f"ConnectTimeout={opts.timeout}",
            "-o",
            "PreferredAuthentications=none",
            "-p",
            str(remote.port or 22),
            # Use non-existent "dummy" user to test SSH port availability
            # This will fail auth but confirms SSH service is responding
            f"dummy@{remote.address.strip()}",
            "true",
        ]
    )

    try:
        res = run(
            cmd,
            options=RunOpts(
                timeout=opts.timeout,
                check=False,
                log=Log.NONE,  # Suppress output for this connectivity test
            ),
        )

        # Testing if SSH service is responding on target
        # We expect auth to fail with "dummy" user - this confirms SSH is alive
        # Check for SSH-related errors in stderr
        if (
            "Permission denied" in res.stderr
            or "No supported authentication" in res.stderr
        ):
            return  # Server is reachable, auth failed as expected

        msg = "Connection failed: SSH server not reachable"
        raise ClanError(msg)

    except ClanCmdTimeoutError as e:
        msg = f"Connection timeout after {opts.timeout}s"
        raise ClanError(msg) from e


@API.register
def verify_machine_connectivity(
    remote: Remote,
    timeout: int = 300,
    initial_delay: int = 10,
    retry_interval: int = 5,
    max_retry_interval: int = 60,
) -> None:
    """
    Verify that a machine is reachable and accessible via SSH with retry logic.

    This function is designed to be used after machine installation to ensure
    the machine has rebooted and is accessible for subsequent operations.

    Args:
        remote: The remote host to verify connectivity for
        timeout: Maximum time in seconds to wait for connectivity (default: 300)
        initial_delay: Initial delay in seconds before first attempt (default: 10)
        retry_interval: Initial retry interval in seconds (default: 5)
        max_retry_interval: Maximum retry interval in seconds (default: 60)

    Raises:
        ClanError: If the machine is not reachable within the timeout period
    """
    start_time = time.time()
    attempt = 0
    current_retry_interval = retry_interval

    cmdlog.info(
        f"Waiting for {remote.target} to become reachable (timeout: {timeout}s)..."
    )

    # Initial delay to allow machine to start rebooting
    if initial_delay > 0:
        cmdlog.debug(f"Waiting {initial_delay}s for machine to begin reboot...")
        time.sleep(initial_delay)

    while time.time() - start_time < timeout:
        attempt += 1
        elapsed = int(time.time() - start_time)

        cmdlog.debug(
            f"Connectivity check attempt {attempt} for {remote.target} "
            f"(elapsed: {elapsed}s/{timeout}s)"
        )

        # First check if SSH port is reachable
        try:
            check_machine_ssh_reachable(remote, ConnectionOptions(timeout=20))
            cmdlog.debug(f"SSH port is reachable on {remote.target}")

            # Then check if we can actually login
            check_machine_ssh_login(remote, ConnectionOptions(timeout=20))
            cmdlog.info(
                f"Successfully verified connectivity to {remote.target} "
                f"after {elapsed}s ({attempt} attempts)"
            )
            return

        except ClanError as e:
            remaining = timeout - elapsed
            if remaining <= 0:
                msg = (
                    f"Failed to verify connectivity to {remote.target} after "
                    f"{timeout}s ({attempt} attempts). Last error: {e}"
                )
                raise ClanError(msg) from e

            # Log the specific error for debugging
            cmdlog.debug(
                f"Attempt {attempt} failed: {e}. "
                f"Retrying in {current_retry_interval}s... "
                f"(remaining: {remaining}s)"
            )

            # Sleep for the retry interval, but not longer than remaining time
            sleep_time = min(current_retry_interval, remaining)
            time.sleep(sleep_time)

            # Exponential backoff with max limit
            current_retry_interval = min(current_retry_interval * 2, max_retry_interval)

    # Timeout reached
    msg = (
        f"Connectivity verification timeout: Failed to connect to {remote.target} "
        f"after {timeout}s ({attempt} attempts). The machine may still be rebooting "
        f"or there may be network/configuration issues."
    )
    raise ClanError(msg)
