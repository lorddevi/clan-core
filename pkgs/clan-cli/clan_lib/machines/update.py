import json
import logging
import os
import re
import shlex
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Any, cast

from clan_cli.facts.generate import generate_facts
from clan_cli.facts.upload import upload_secrets
from clan_cli.vars.generate import generate_vars
from clan_cli.vars.upload import upload_secret_vars

from clan_lib.api import API
from clan_lib.async_run import is_async_cancelled
from clan_lib.cmd import Log, MsgColor, RunOpts, run
from clan_lib.colors import AnsiColor
from clan_lib.errors import ClanError
from clan_lib.machines.machines import Machine
from clan_lib.nix import nix_command, nix_metadata
from clan_lib.ssh.host import Host
from clan_lib.ssh.localhost import LocalHost
from clan_lib.ssh.remote import Remote

log = logging.getLogger(__name__)


@dataclass
class GenerationInfo:
    """System generation information."""

    number: str | None
    path: str | None


@dataclass
class RollbackStatus:
    """Status of rollback detection."""

    detected: bool
    reason: str


# ==============================
# Exception Hierarchy
# ==============================


class DeploymentError(ClanError):
    """Base class for deployment-related errors."""


class ConnectivityError(DeploymentError):
    """Network connectivity issues during deployment."""


class RollbackDetectedError(DeploymentError):
    """Rollback was detected during deployment."""


class TimerOperationError(DeploymentError):
    """Error in rollback timer operations."""


class GenerationVerificationError(DeploymentError):
    """Error verifying system generation."""


class InvalidMachineError(DeploymentError):
    """Invalid machine configuration or class."""


# ==============================
# Data Classes and Types
# ==============================


@dataclass(frozen=True)
class ConnectivityConfig:
    """Configuration for connectivity checks."""

    timeout: int = 60
    initial_delay: int = 5
    retry_interval: int = 3


@dataclass(frozen=True)
class SafeModeConfig:
    """Safe mode configuration parameters."""

    enabled: bool
    rollback_timer_minutes: int
    pre_deployment_generation: GenerationInfo | None = None
    timer_names: tuple[str, ...] | None = None
    timer_id: str | None = None


@dataclass(frozen=True)
class DeploymentContext:
    """Immutable deployment context with all required connections."""

    machine: Machine
    target_host: Host
    build_host: Host
    target_host_root: Host
    upload_inputs: bool
    safe_mode_config: SafeModeConfig | None = None


@dataclass(frozen=True)
class DeploymentResult:
    """Result of a deployment operation."""

    success: bool
    return_code: int
    deployed_generation: str | None = None
    error_message: str | None = None
    stdout: str = ""
    stderr: str = ""


# ==============================
# Constants
# ==============================

# Default connectivity configuration
DEFAULT_CONNECTIVITY = ConnectivityConfig()


# ==============================
# Validation Functions
# ==============================


def validate_machine_class(machine: Machine) -> None:
    """Validate machine class is supported for the operation.

    Args:
        machine: Machine instance to validate

    Raises:
        InvalidMachineError: If machine class is not supported
    """
    if machine._class_ not in ["nixos", "darwin"]:
        msg = f"Unsupported machine class: {machine._class_}. Supported: nixos, darwin"
        raise InvalidMachineError(msg)


def validate_rollback_timer(timer_minutes: int) -> int:
    """Validate rollback timer is within acceptable bounds.

    Args:
        timer_minutes: Rollback timer in minutes

    Returns:
        Validated timer value

    Raises:
        ValueError: If timer is outside acceptable range
    """
    if timer_minutes < 1:
        msg = "Rollback timer must be at least 1 minute"
        raise ValueError(msg)
    if timer_minutes > 60:
        msg = "Rollback timer cannot exceed 60 minutes"
        raise ValueError(msg)
    return timer_minutes


def is_valid_nix_store_path(path: str) -> bool:
    """Check if path is a valid nix store path.

    Args:
        path: Path to validate

    Returns:
        True if path is a valid nix store path
    """
    return path.startswith("/nix/store/") and len(path) > len("/nix/store/")


def extract_nix_options_from_command(
    switch_cmd: list[str], machine_class: str
) -> list[str]:
    """Extract nix options from the built switch command.

    Args:
        switch_cmd: The deployment command
        machine_class: Type of machine (nixos/darwin)

    Returns:
        List of nix options extracted from command
    """
    if "--flake" not in switch_cmd:
        return []

    flake_idx = switch_cmd.index("--flake")

    # Both nixos and darwin use the same extraction pattern
    command_parts_to_skip = 2  # command name + action (switch/test)
    return switch_cmd[command_parts_to_skip : flake_idx + 2]


def get_pre_deployment_generation(target_host: Host) -> GenerationInfo:
    """
    Get current generation number and path before deployment.

    Returns:
        GenerationInfo with number and path
    """
    # Get generation number from profile link
    gen_result = target_host.run(
        ["sh", "-c", "timeout 10 readlink /nix/var/nix/profiles/system"],
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    gen_num = None
    if gen_result.returncode == 0:
        match = re.search(r"system-(\d+)-link", gen_result.stdout)
        if match:
            gen_num = match.group(1)

    # Get current system path
    path_result = target_host.run(
        ["sh", "-c", "timeout 10 readlink -f /run/current-system"],
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    gen_path = path_result.stdout.strip() if path_result.returncode == 0 else None

    return GenerationInfo(number=gen_num, path=gen_path)


def is_local_input(node: dict[str, dict[str, str]]) -> bool:
    locked = node.get("locked")
    if not locked:
        return False
    # matches path and git+file://
    local = (
        locked["type"] == "path"
        # local vcs inputs i.e. git+file:///
        or re.match(r"^file://", locked.get("url", "")) is not None
    )
    if local:
        print(f"[WARN] flake input has local node: {json.dumps(node)}")
    return local


def upload_sources(machine: Machine, ssh: Host, upload_inputs: bool) -> str:
    env = ssh.nix_ssh_env(os.environ.copy())

    flake_url = (
        str(machine.flake.path) if machine.flake.is_local else machine.flake.identifier
    )
    flake_data = nix_metadata(flake_url)
    has_path_inputs = any(
        is_local_input(node) for node in flake_data["locks"]["nodes"].values()
    )

    # Construct the remote URL with proper parameters for Darwin
    remote_url_base = ssh.target
    remote_program_params = ""
    # MacOS doesn't come with a proper login shell for ssh and therefore doesn't have nix in $PATH as it doesn't source /etc/profile

    if not has_path_inputs and not upload_inputs:
        # Just copy the flake to the remote machine, we can substitute other inputs there.
        path = flake_data["path"]
        if machine._class_ == "darwin":
            remote_program_params = "?remote-program=bash -lc 'exec nix-daemon --stdio'"
        remote_url = f"ssh-ng://{remote_url_base}{remote_program_params}"
        cmd = nix_command(
            [
                "copy",
                "--to",
                remote_url,
                "--no-check-sigs",
                path,
            ]
        )
        run(
            cmd,
            RunOpts(
                env=env,
                needs_user_terminal=True,
                error_msg="failed to upload sources",
                prefix=machine.name,
            ),
        )
        return path

    # Slow path: we need to upload all sources to the remote machine
    # Don't use ssh-ng here. It makes `flake archive` fail, despite root@..., with:
    #   cannot add path '/nix/store/...' because it lacks a signature by a trusted key
    # The issue is the missing `--no-check-sigs` option in `nix flake archive`.
    if machine._class_ == "darwin":
        remote_program_params = (
            "?remote-program=bash -lc 'exec nix-store --serve --write'"
        )
    remote_url = f"ssh://{remote_url_base}{remote_program_params}"
    cmd = nix_command(
        [
            "flake",
            "archive",
            "--to",
            remote_url,
            "--json",
            flake_url,
        ]
    )
    proc = run(
        cmd,
        RunOpts(
            env=env,
            needs_user_terminal=True,
            error_msg="failed to upload sources",
            prefix=machine.name,
        ),
    )

    try:
        return json.loads(proc.stdout)["path"]
    except (json.JSONDecodeError, OSError) as e:
        msg = f"failed to parse output of {shlex.join(cmd)}: {e}\nGot: {proc.stdout}"
        raise ClanError(msg) from e


@API.register
def cancel_rollback_timers(
    target_host: Host, safe_mode_timers: tuple[str, ...] | None
) -> None:
    """Cancel any active rollback timers.

    Args:
        target_host: Host connection to run cancellation on
        safe_mode_timers: Timer names to cancel

    Raises:
        TimerOperationError: If critical failure in timer cancellation
    """
    if not safe_mode_timers:
        return

    for timer_name in safe_mode_timers:
        # Extract timer_id from timer_name (format: clan-rollback-{timer_id})
        timer_id = timer_name.replace("clan-rollback-", "")
        cancel_cmd = [
            "clan-rollback",
            "--action",
            "cancel",
            "--timer-id",
            timer_id,
        ]
        try:
            cancel_ret = target_host.run(
                cancel_cmd,
                RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
            )
            if cancel_ret.returncode == 0:
                log.debug(f"Cancelled timer: {timer_name}")
            else:
                log.debug(
                    f"Could not cancel timer {timer_name} (may have already fired)"
                )
        except (ConnectionError, TimeoutError) as e:
            # Network issues are recoverable, just log
            log.debug(f"Network error cancelling timer {timer_name}: {e}")
        except Exception as e:
            # Unexpected errors might be more serious
            log.warning(f"Unexpected error cancelling timer {timer_name}: {e}")


def build_deployment_command(
    machine: Machine,
    path: str,
    safe_mode: bool,
    target_host: Remote | LocalHost,
    target_is_build_host: bool,
) -> list[str]:
    """Build the deployment command for nixos-rebuild or darwin-rebuild.

    Args:
        machine: The Machine instance to deploy.
        path: Path to the uploaded flake sources.
        safe_mode: Whether safe mode is enabled.
        target_host: The target host connection.
        target_is_build_host: Whether target and build hosts are the same.

    Returns:
        The complete command to run for deployment.

    Raises:
        InvalidMachineError: If machine class is not supported
    """
    validate_machine_class(machine)
    nix_options = machine.flake.nix_options if machine.flake.nix_options else []

    nix_options = [
        "--show-trace",
        "--option",
        "keep-going",
        "true",
        "--option",
        "accept-flake-config",
        "true",
        "-L",
        *nix_options,
        "--flake",
        f"{path}#{machine.name}",
    ]

    if machine._class_ == "nixos":
        nix_options += [
            "--fast",
            "--build-host",
            "",
        ]

        if not target_is_build_host:
            nix_options += ["--target-host", target_host.target]

            if target_host.user != "root":
                nix_options += ["--use-remote-sudo"]

        # Safe mode: use 'test' instead of 'switch' for phase 1
        if safe_mode and isinstance(target_host, Remote):
            switch_cmd = ["nixos-rebuild", "test", *nix_options]
        else:
            switch_cmd = ["nixos-rebuild", "switch", *nix_options]
    elif machine._class_ == "darwin":
        # use absolute path to darwin-rebuild
        # Darwin doesn't support safe mode
        switch_cmd = [
            "/run/current-system/sw/bin/darwin-rebuild",
            "switch",
            *nix_options,
        ]
    else:
        msg = f"Unsupported machine class: {machine._class_}"
        raise ClanError(msg)

    return switch_cmd


def initialize_safe_mode(
    machine: Machine,
    target_host: Remote | LocalHost,
    target_host_root: Host,
    rollback_timer: int,
) -> tuple[GenerationInfo | None, tuple[str, ...] | None, str | None]:
    """Initialize safe mode with rollback timer and pre-deployment generation capture.

    Args:
        machine: The Machine instance.
        target_host: The target host connection.
        target_host_root: The target host with root privileges.
        rollback_timer: Minutes before automatic rollback.

    Returns:
        Tuple of (pre_deployment_generation, safe_mode_timers, timer_id).
    """
    # Clean up any stale rollback timers and services from previous deployments
    cleanup_cmd = [
        "sh",
        "-c",
        "systemctl list-units 'clan-rollback-*' --no-legend --no-pager | awk '{print $1}' | xargs -r systemctl stop 2>/dev/null || true",
    ]
    target_host_root.run(
        cleanup_cmd,
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )
    log.debug(
        "Cleaned up any stale rollback timers and services from previous deployments"
    )

    # Get current generation info before deployment
    gen_info = get_pre_deployment_generation(target_host_root)
    pre_deploy_generation_num = gen_info.number
    pre_deploy_generation_path = gen_info.path

    log.info(
        "Safe mode active. Using two-phase deployment: "
        "'nixos-rebuild test' followed by 'nixos-rebuild boot' after verification."
    )

    # Show current generation prominently
    if pre_deploy_generation_num:
        log.info(f"Current generation: #{pre_deploy_generation_num}")
    if pre_deploy_generation_path:
        # Extract just the hash part for cleaner display
        from pathlib import Path

        store_name = Path(pre_deploy_generation_path).name
        log.info(f"Current system: {store_name}")

    log.debug(
        f"Full pre-deployment details: #{pre_deploy_generation_num} at {pre_deploy_generation_path}"
    )

    # Validate rollback timer
    try:
        rollback_timer = validate_rollback_timer(rollback_timer)
    except ValueError as e:
        log.warning(f"Invalid rollback timer: {e}. Using default of 5 minutes.")
        rollback_timer = 5

    # Schedule automatic recovery using the embedded rollback script
    rollback_cmd = [
        "clan-rollback",
        "--action",
        "schedule",
        "--rollback-minutes",
        str(rollback_timer),
    ]

    # Add pre-deployment generation if available and valid
    if pre_deploy_generation_path:
        # Validate path format (should be /nix/store/...)
        if is_valid_nix_store_path(pre_deploy_generation_path):
            rollback_cmd.extend(["--pre-deploy-generation", pre_deploy_generation_path])
        else:
            log.warning(
                f"Invalid pre-deployment generation path: {pre_deploy_generation_path}"
            )

    log.debug(f"Scheduling automatic rollback timer ({rollback_timer} minutes)...")
    log.debug(f"Pre-deployment generation: {pre_deploy_generation_num}")
    log.debug(f"Pre-deployment system: {pre_deploy_generation_path}")

    # Schedule rollback timer using the embedded script
    rollback_ret = target_host_root.run(
        rollback_cmd,
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    if rollback_ret.returncode == 0:
        # Extract timer name from output with robust error handling
        timer_id = None
        rollback_timer_name = None
        try:
            output_lines = (
                rollback_ret.stdout.splitlines() if rollback_ret.stdout else []
            )
            timer_lines = [
                line for line in output_lines if line.startswith("[TIMER_ID] ")
            ]

            if len(timer_lines) > 1:
                log.warning(
                    f"Multiple timer IDs found in output, using first: {timer_lines}"
                )

            if timer_lines:
                rollback_timer_name = timer_lines[0].replace("[TIMER_ID] ", "").strip()
                # Extract timer_id from the full name (clan-rollback-{timer_id})
                if rollback_timer_name.startswith("clan-rollback-"):
                    timer_id = rollback_timer_name.replace("clan-rollback-", "")
                    log.debug(f"Extracted timer: {rollback_timer_name}")
                else:
                    log.warning(
                        f"Invalid timer name format received: {rollback_timer_name!r}"
                    )
                    timer_id = None
                    rollback_timer_name = None
            else:
                log.warning("No [TIMER_ID] found in rollback script output")
                if rollback_ret.stdout:
                    log.debug(f"Script output was: {rollback_ret.stdout[:200]}")
                else:
                    log.debug("Script produced no output")
        except Exception as e:
            log.warning(f"Error parsing rollback script output: {e}")
            timer_id = None
            rollback_timer_name = None

        if timer_id and rollback_timer_name:
            log.info(
                f"Rollback timer scheduled: {rollback_timer_name} ({rollback_timer} min)"
            )
            return gen_info, (rollback_timer_name,), timer_id
        log.warning("Failed to extract timer ID from rollback script output.")
        log.warning("Continuing deployment without timer ID tracking")
        return gen_info, None, None
    log.warning("Failed to schedule rollback timer. Proceeding without safe mode.")
    return gen_info, None, None


def execute_deployment(
    switch_cmd: list[str],
    build_host: Host,
    machine: Machine,
    nix_options: list[str],
    safe_mode: bool,
    target_host: Remote | LocalHost,
    target_host_root: Host,
    safe_mode_timers: tuple[str, ...] | None,
) -> tuple[Any, str | None]:
    """Execute the deployment command with retry logic.

    Args:
        switch_cmd: The deployment command to run.
        build_host: The build host to run the command on.
        machine: The Machine instance.
        nix_options: Nix command options.
        safe_mode: Whether safe mode is enabled.
        target_host: The target host connection.
        target_host_root: The target host with root privileges.
        safe_mode_timers: Active rollback timers.

    Returns:
        Tuple of (command_result, deployed_generation_path).
    """
    remote_env = build_host.nix_ssh_env(control_master=False)
    ret = build_host.run(
        switch_cmd,
        RunOpts(
            check=False,
            log=Log.BOTH,
            msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
            needs_user_terminal=True,
        ),
        extra_env=remote_env,
    )

    # Capture the deployed generation path if successful
    deployed_generation = None
    if (
        ret.returncode == 0
        and safe_mode
        and machine._class_ == "nixos"
        and isinstance(target_host, Remote)
    ):
        # Extract the deployed generation from nixos-rebuild output
        match = re.search(r"/nix/store/[a-z0-9]+-nixos-system-[^\s]+", ret.stdout)
        if match:
            deployed_generation = match.group(0)
            log.debug(f"Expected deployed generation: {deployed_generation}")

    if is_async_cancelled():
        # Cancel any active rollback timers before returning
        if safe_mode and safe_mode_timers:
            log.info("Cancelling rollback timers due to cancellation...")
            cancel_rollback_timers(target_host_root, safe_mode_timers)
        return ret, None

    # retry nixos-rebuild switch if the first attempt failed
    if ret.returncode != 0:
        # Hint user to --upload-inputs on issues with flake inputs
        if "… while fetching the input" in ret.stderr:
            msg = (
                "Detected potential issue when fetching flake inputs on remote."
                "\nTry running the update with --update-inputs to prefetch inputs "
                "locally and upload them instead."
            )
            raise ClanError(msg)
        try:
            is_mobile = machine.select(
                "config.system.clan.deployment.nixosMobileWorkaround"
            )
        except Exception:
            is_mobile = False
        # if the machine is mobile, we retry to deploy with the mobile workaround method
        if is_mobile:
            machine.info(
                "Mobile machine detected, applying workaround deployment method"
            )
        ret = build_host.run(
            ["nixos-rebuild", "test", *nix_options] if is_mobile else switch_cmd,
            RunOpts(
                log=Log.BOTH,
                msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
                needs_user_terminal=True,
            ),
            extra_env=remote_env,
        )

    return ret, deployed_generation


def check_timer_status(target_host_root: Host, timer_id: str) -> bool:
    """Check if rollback timer has fired.

    Args:
        target_host_root: Host with root privileges
        timer_id: The timer ID to check

    Returns:
        True if timer has fired, False otherwise
    """
    service_name = f"clan-rollback-{timer_id}.service"

    # First check if the service exists at all
    check_exists_cmd = ["systemctl", "list-units", "--all", service_name]
    exists_result = target_host_root.run(
        check_exists_cmd,
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    # If service doesn't exist in list, it may have already been cleaned up after firing
    if service_name not in exists_result.stdout:
        log.debug(
            f"Timer service {service_name} not found - may have been cleaned up after firing"
        )
        # Check journal for evidence of the service running
        journal_cmd = [
            "sh",
            "-c",
            f"journalctl -u {service_name} -n 10 --no-pager | grep -q 'Rollback procedure completed'",
        ]
        journal_result = target_host_root.run(
            journal_cmd,
            RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
        )
        if journal_result.returncode == 0:
            log.info(f"Timer {timer_id} completed rollback (found in journal)")
            return True

    # Check the service properties if it exists
    timer_check_cmd = [
        "sh",
        "-c",
        f"systemctl show {service_name} --property=SubState,Result,ExecMainExitTimestamp",
    ]
    timer_status = target_host_root.run(
        timer_check_cmd,
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    if not timer_status.stdout:
        return False

    properties = _parse_systemd_properties(timer_status.stdout)
    fired = _is_timer_fired(properties)

    if fired:
        log.info(
            f"Timer {timer_id} has fired (SubState={properties.get('SubState')}, Result={properties.get('Result')})"
        )

    return fired


def _parse_systemd_properties(stdout: str) -> dict[str, str]:
    """Parse systemd properties from command output."""
    properties = {}
    for line in stdout.strip().split("\n"):
        if "=" in line:
            key, value = line.split("=", 1)
            properties[key] = value
    return properties


def _is_timer_fired(properties: dict[str, str]) -> bool:
    """Determine if timer has fired based on systemd properties."""
    return (
        properties.get("SubState") == "dead"
        and bool(properties.get("ExecMainExitTimestamp", "").strip())
        and properties.get("ExecMainExitTimestamp") != "n/a"
    )


def detect_rollback(
    timer_fired: bool,
    timer_id: str | None,
    current_gen_path: str | None,
    pre_deploy_gen_path: str | None,
) -> RollbackStatus:
    """Detect if rollback occurred based on timer and generation status.

    Args:
        timer_fired: Whether the rollback timer has fired
        timer_id: The timer ID (if available)
        current_gen_path: Current generation path
        pre_deploy_gen_path: Pre-deployment generation path

    Returns:
        RollbackStatus with detection result and reason
    """
    if timer_fired:
        log.info("Rollback timer has fired - system has been restored")
        return RollbackStatus(detected=True, reason="Timer fired")

    if not current_gen_path or not pre_deploy_gen_path:
        log.warning("Could not verify deployment status - proceeding cautiously")
        return RollbackStatus(detected=False, reason="Missing generation info")

    if current_gen_path == pre_deploy_gen_path:
        if timer_id is None:
            log.warning(
                "System path unchanged after deployment - possible rollback or no changes needed"
            )
            return RollbackStatus(detected=False, reason="No timer ID available")
        # Path unchanged could mean rollback already completed or no changes
        log.warning(
            "System path unchanged after deployment - rollback may have occurred"
        )
        return RollbackStatus(
            detected=False, reason="Path unchanged - possible rollback"
        )
    log.debug("Deployment active: running new configuration")
    log.debug(f"  Pre-deployment:  {pre_deploy_gen_path}")
    log.debug(f"  Current:         {current_gen_path}")
    return RollbackStatus(detected=False, reason="Deployment active")


def verify_deployment_success(
    deployed_generation: str | None,
    final_gen_info: GenerationInfo,
    pre_deploy_gen_info: GenerationInfo,
) -> bool:
    """Verify that deployment was successful.

    Args:
        deployed_generation: Expected deployed generation path
        final_gen_info: Final generation information
        pre_deploy_gen_info: Pre-deployment generation information

    Returns:
        True if deployment was successful, False otherwise
    """
    # First try to verify by path
    if deployed_generation and final_gen_info.path:
        if final_gen_info.path == deployed_generation:
            log.info("Deployment verified: system is running expected configuration")
            log.debug(f"  Expected: {deployed_generation}")
            log.debug(f"  Current:  {final_gen_info.path}")
            return True

    # Check if we're redeploying the same configuration
    if final_gen_info.path and pre_deploy_gen_info.path:
        if final_gen_info.path == pre_deploy_gen_info.path:
            # Check if this was intentional (redeploying same config)
            if deployed_generation == pre_deploy_gen_info.path:
                log.info(
                    "Configuration already up to date (redeploying same configuration)"
                )
                return True

    # Fall back to generation number verification
    if pre_deploy_gen_info.number and final_gen_info.number:
        try:
            pre_num = int(pre_deploy_gen_info.number)
            final_num = int(final_gen_info.number)

            if final_num > pre_num:
                log.info(
                    f"Generation updated: #{pre_deploy_gen_info.number} → #{final_gen_info.number}"
                )
                return True
            if final_num == pre_num:
                # Generation didn't advance - could be same config or rollback
                if deployed_generation == pre_deploy_gen_info.path:
                    log.info("Configuration already up to date (no changes needed)")
                    return True
                # Generation didn't advance and different config - likely a rollback
                log.warning("Generation number did not advance after deployment")
                log.warning(f"  Pre-deploy:  generation #{pre_deploy_gen_info.number}")
                log.warning(f"  Final:       generation #{final_gen_info.number}")
            else:
                # Generation went backwards - definitely a rollback
                log.warning("Generation number went backwards - rollback detected")
                log.warning(f"  Pre-deploy:  generation #{pre_deploy_gen_info.number}")
                log.warning(f"  Final:       generation #{final_gen_info.number}")
            return False
        except ValueError:
            log.warning("Could not parse generation numbers")
            return False

    return False


def format_recovery_message(
    target: str, rollback_timer: int, timer_id: str | None
) -> str:
    """Format the recovery message for deployment failures."""
    return f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DEPLOYMENT VERIFICATION FAILED - AUTOMATIC ROLLBACK ACTIVE

Connection lost to: {target}
Rollback in ~{rollback_timer} minutes to previous generation

Next steps:
  1. Wait {rollback_timer + 1} minutes for rollback
  2. Reconnect: ssh {target}
  3. Check logs: journalctl -u 'clan-rollback-{timer_id or "*"}'

The deployment was NOT made permanent. Machine will auto-recover.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""


def verify_and_finalize_safe_deployment(
    machine: Machine,
    target_host: Remote | LocalHost,
    target_host_root: Host,
    build_host: Host,
    nix_options: list[str],
    safe_mode_timers: tuple[str, ...] | None,
    timer_id: str | None,
    pre_deploy_generation: GenerationInfo | None,
    rollback_timer: int,
    deployed_generation: str | None = None,
) -> None:
    """Verify connectivity and finalize safe mode deployment.

    Args:
        machine: The Machine instance.
        target_host: The target host connection.
        target_host_root: The target host with root privileges.
        build_host: The build host.
        nix_options: Nix command options.
        safe_mode_timers: Active rollback timers.
        timer_id: The timer ID for rollback.
        pre_deploy_generation: Pre-deployment generation info.
        rollback_timer: Minutes before automatic rollback.
    """
    if not pre_deploy_generation:
        log.warning("No pre-deployment generation info available")
        return

    log.debug("Phase 1 completed. Verifying connectivity before making permanent...")

    try:
        from clan_lib.network.check import check_machine_connectivity

        # Quick connectivity check with timeout
        connectivity = DEFAULT_CONNECTIVITY
        log.debug(
            f"Verifying connectivity to {target_host.target} (timeout: {connectivity.timeout}s)..."
        )
        check_machine_connectivity(
            remote=cast(Remote, target_host),
            timeout=connectivity.timeout,
            initial_delay=connectivity.initial_delay,
            retry_interval=connectivity.retry_interval,
        )

        log.debug("Connectivity verified. Checking generation status...")

        # Get current generation to detect rollback
        current_gen_info = get_pre_deployment_generation(target_host_root)

        # Show what generation we're at now
        if current_gen_info.number:
            log.info(f"Post-deployment generation: #{current_gen_info.number}")

        # Check if rollback timer fired
        timer_fired = False
        if timer_id:
            timer_fired = check_timer_status(target_host_root, timer_id)
            if timer_fired:
                log.debug(f"Rollback timer {timer_id} has fired")

        # Detect rollback
        rollback_status = detect_rollback(
            timer_fired,
            timer_id,
            current_gen_info.path,
            pre_deploy_generation.path,
        )

        if rollback_status.detected:
            # Cancel timer before raising exception
            if safe_mode_timers:
                cancel_rollback_timers(target_host_root, safe_mode_timers)
            rollback_msg = "Rollback completed - system has been restored to the previous stable configuration."
            raise RollbackDetectedError(rollback_msg)

        # Check if deployment was successful
        deployment_success = verify_deployment_success(
            deployed_generation,
            current_gen_info,
            pre_deploy_generation,
        )

        if not deployment_success:
            # System path unchanged and not intentional - likely a rollback
            if current_gen_info.path == pre_deploy_generation.path:
                log.warning("System path unchanged after nixos-rebuild test")
                log.warning(
                    "This likely indicates a rollback - checking more thoroughly..."
                )

                # Wait a moment for rollback to complete and check journal
                import time

                time.sleep(2)

                if timer_id:
                    timer_fired_recheck = check_timer_status(target_host_root, timer_id)
                    if timer_fired_recheck:
                        log.error(
                            "Rollback confirmed via journal - aborting deployment"
                        )
                        # Cancel timer before raising exception
                        if safe_mode_timers:
                            cancel_rollback_timers(target_host_root, safe_mode_timers)
                        rollback_msg = "Rollback detected - system restored to previous configuration"
                        raise RollbackDetectedError(rollback_msg)

                # Even if we can't confirm via journal, don't proceed if path unchanged
                log.warning(
                    "Cannot confirm deployment succeeded - system path unchanged"
                )
                log.warning(
                    "Likely rollback occurred - aborting to prevent invalid boot generation"
                )
                # Cancel timer before raising exception
                if safe_mode_timers:
                    cancel_rollback_timers(target_host_root, safe_mode_timers)
                rollback_msg = "Likely rollback detected - system configuration unchanged after test"
                raise RollbackDetectedError(rollback_msg)
            # Different failure scenario
            log.error("Deployment verification failed")
            # Cancel timer before raising exception
            if safe_mode_timers:
                cancel_rollback_timers(target_host_root, safe_mode_timers)
            error_msg = "Deployment verification failed"
            raise DeploymentError(error_msg)

        # Only proceed if we're certain the deployment is active
        if deployment_success:
            log.info(
                "Deployment verified successfully, proceeding to make permanent..."
            )
        else:
            log.info("Deployment appears successful, proceeding to make permanent...")

        # Cancel rollback timer only if no rollback detected
        if safe_mode_timers:
            cancel_rollback_timers(target_host_root, safe_mode_timers)
            log.debug("Rollback timer cancelled successfully.")

        log.info("Making deployment permanent...")

        # Phase 2: Run nixos-rebuild boot to make it permanent
        boot_cmd = ["nixos-rebuild", "boot", *nix_options]
        remote_env = build_host.nix_ssh_env(control_master=False)
        boot_ret = build_host.run(
            boot_cmd,
            RunOpts(
                log=Log.BOTH,
                msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
                needs_user_terminal=True,
            ),
            extra_env=remote_env,
        )

        if boot_ret.returncode != 0:
            log.error("Failed to make deployment permanent with 'nixos-rebuild boot'")
            # Cancel rollback timers since deployment failed
            if safe_mode_timers:
                log.info("Cancelling rollback timers due to boot failure...")
                cancel_rollback_timers(target_host_root, safe_mode_timers)
            boot_failed_msg = "Phase 2 (nixos-rebuild boot) failed"
            raise DeploymentError(boot_failed_msg)

        # Final generation verification after boot
        final_gen_info = get_pre_deployment_generation(target_host_root)

        # Show final generation after boot
        if final_gen_info.number:
            log.info(f"Final generation after boot: #{final_gen_info.number}")

        # Check if rollback occurred during boot phase (shouldn't happen if timer was cancelled)
        if final_gen_info.path == pre_deploy_generation.path:
            # System is back to pre-deployment state - rollback must have occurred
            log.error(
                "System reverted to pre-deployment state after boot - rollback occurred"
            )
            rollback_msg = "Deployment was rolled back after boot phase"
            raise RollbackDetectedError(rollback_msg)

        # Verify deployment was successful
        deployment_verified = verify_deployment_success(
            deployed_generation,
            final_gen_info,
            pre_deploy_generation,
        )

        if not deployment_verified:
            generation_not_updated_msg = (
                "Deployment failed - system generation was not updated as expected"
            )
            raise GenerationVerificationError(generation_not_updated_msg)

        log.info("Deployment completed successfully.")

    except RollbackDetectedError:
        # Rollback was detected and handled correctly
        log.info("Rollback was successfully detected and deployment was aborted")
        log.info("System remains in safe state at previous generation")
        # Don't try to cancel timers - they already did their job
        raise
    except (ConnectionError, TimeoutError) as e:
        log.error(f"Connectivity verification failed: {e}")
        # Provide clear information about what's happening
        recovery_msg = format_recovery_message(
            target_host.target, rollback_timer, timer_id
        )
        log.error(recovery_msg)

        # Raise a proper exception to indicate deployment failure
        error_msg = (
            f"Deployment verification failed - connection lost to {target_host.target}. "
            f"Automatic rollback will occur in ~{rollback_timer} minutes."
        )
        raise ConnectivityError(error_msg) from e
    except Exception as e:
        # Check if this is a rollback-related error
        error_msg = str(e).lower()
        if "rollback" in error_msg or "restored" in error_msg:
            log.info(
                "Deployment verification stopped: Rollback has restored system to previous state"
            )
            # Don't try to cancel timers if rollback occurred
            raise

        # Check if this is a deployment failure (not rollback)
        if "generation was not updated" in error_msg or "did not advance" in error_msg:
            log.warning("Deployment verification failed - checking for rollback")
            # Check if timer fired to determine if it was a rollback
            if timer_id and check_timer_status(target_host_root, timer_id):
                log.info(
                    "Rollback timer fired - system restored to previous configuration"
                )
                rollback_msg = "Deployment rolled back to previous stable configuration"
                raise RollbackDetectedError(rollback_msg) from e
            # Not a rollback, just a failure
            log.error("Deployment failed without rollback")
            if safe_mode_timers:
                log.info("Cancelling rollback timers...")
                cancel_rollback_timers(target_host_root, safe_mode_timers)
            raise

        # Other unexpected errors
        log.error(f"Unexpected error during deployment verification: {e}")
        if safe_mode_timers:
            log.info("Cancelling rollback timers due to unexpected error...")
            cancel_rollback_timers(target_host_root, safe_mode_timers)
        raise


def run_machine_update(
    machine: Machine,
    target_host: Remote | LocalHost,
    build_host: Remote | LocalHost | None,
    upload_inputs: bool = False,
    safe_mode: bool = False,
    rollback_timer: int = 5,
) -> None:
    """Update an existing machine using nixos-rebuild or darwin-rebuild.
    Args:
        machine: The Machine instance to deploy.
        target_host: Remote object representing the target host for deployment.
        build_host: Optional Remote object representing the build host.
        upload_inputs: Whether to upload flake inputs from the local.
        safe_mode: Enable two-phase deployment (test then boot) for safe updates.
        rollback_timer: Minutes before automatic rollback (default: 5).
    Raises:
        ClanError: If the machine is not found in the inventory or if there are issues with
            generating facts or variables.
    """

    with ExitStack() as stack:
        _target_host: Host = cast(
            Host, stack.enter_context(target_host.host_connection())
        )
        _build_host: Host
        # If no build host is specified, use the target host as the build host.
        if build_host is None:
            _build_host = _target_host
        else:
            _build_host = cast(Host, stack.enter_context(build_host.host_connection()))

        # Some operations require root privileges on the target host.
        target_host_root = stack.enter_context(_target_host.become_root())

        # Generate facts and variables
        generate_facts([machine], service=None, regenerate=False)
        generate_vars([machine], generator_name=None, regenerate=False)

        # Upload secrets to the target host using root
        upload_secrets(machine, target_host_root)
        upload_secret_vars(machine, target_host_root)

        # Upload the flake's source to the build host.
        path = upload_sources(machine, _build_host, upload_inputs)

        # Determine if safe mode can be used (requires NixOS and remote target)
        can_use_safe_mode = (
            safe_mode and machine._class_ == "nixos" and isinstance(target_host, Remote)
        )

        # Build deployment command
        switch_cmd = build_deployment_command(
            machine=machine,
            path=path,
            safe_mode=can_use_safe_mode,
            target_host=target_host,
            target_is_build_host=(_build_host == _target_host),
        )

        # If we build on the target host, we need to become root for building.
        # We are not using --use-remote-sudo here, so that our sudo ask proxy work: https://git.clan.lol/clan/clan-core/pulls/3642
        # We can't do that yet, when a build host is specified.
        if _build_host == _target_host:
            _build_host = target_host_root

        # Initialize safe mode if applicable
        pre_deploy_generation, safe_mode_timers, timer_id = None, None, None
        if can_use_safe_mode:
            pre_deploy_generation, safe_mode_timers, timer_id = initialize_safe_mode(
                machine=machine,
                target_host=target_host,
                target_host_root=target_host_root,
                rollback_timer=rollback_timer,
            )

        # Extract nix_options for execute_deployment
        nix_options = extract_nix_options_from_command(switch_cmd, machine._class_)

        # Execute deployment
        ret, deployed_generation = execute_deployment(
            switch_cmd=switch_cmd,
            build_host=_build_host,
            machine=machine,
            nix_options=nix_options,
            safe_mode=can_use_safe_mode,
            target_host=target_host,
            target_host_root=target_host_root,
            safe_mode_timers=safe_mode_timers,
        )

        # Safe mode: Phase 2 - Verify connectivity and make deployment permanent
        if can_use_safe_mode and ret.returncode == 0:
            verify_and_finalize_safe_deployment(
                machine=machine,
                target_host=target_host,
                target_host_root=target_host_root,
                build_host=_build_host,
                nix_options=nix_options,
                safe_mode_timers=safe_mode_timers,
                timer_id=timer_id,
                pre_deploy_generation=pre_deploy_generation,
                rollback_timer=rollback_timer,
                deployed_generation=deployed_generation,
            )
