import json
import logging
import os
import re
import shlex
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from clan_cli.facts.generate import generate_facts
from clan_cli.facts.upload import upload_secrets
from clan_cli.vars.generate import generate_vars
from clan_cli.vars.upload import upload_secret_vars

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


# Connectivity configuration constants
CONNECTIVITY_TIMEOUT = 60
CONNECTIVITY_INITIAL_DELAY = 5
CONNECTIVITY_RETRY_INTERVAL = 3


@dataclass
class DeploymentContext:
    """Context for deployment operations."""

    machine: Machine
    target_host: Remote | LocalHost
    target_host_root: Host
    build_host: Host
    path: str
    safe_mode: bool
    target_is_build_host: bool
    nix_options: list[str] | None = None


@dataclass
class SafeModeInitResult:
    """Result of safe mode initialization."""

    generation: GenerationInfo
    timer_name: str | None = None
    timer_id: str | None = None

    @property
    def has_timer(self) -> bool:
        """Check if a timer was successfully scheduled."""
        return self.timer_id is not None and self.timer_name is not None


@dataclass
class SafeDeploymentContext:
    """Context for safe mode deployment verification."""

    machine: Machine
    target_host: Remote | LocalHost
    target_host_root: Host
    build_host: Host
    nix_options: list[str]
    safe_mode_timers: tuple[str, ...] | None
    timer_id: str | None
    pre_deploy_generation: GenerationInfo | None
    rollback_timer: int
    deployed_generation: str | None = None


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


def get_pre_deployment_generation(target_host: Host) -> GenerationInfo:
    """
    Get current generation number and path before deployment.

    Returns:
        GenerationInfo with number and path
    """
    # Use clan-rollback to get generation info
    result = target_host.run(
        ["clan-rollback", "--action", "get-generation"],
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    if result.returncode != 0:
        log.warning("Failed to get generation info via clan-rollback")
        return GenerationInfo(number=None, path=None)

    try:
        gen_data = json.loads(result.stdout.strip())
        return GenerationInfo(
            number=gen_data.get("number") or None, path=gen_data.get("path") or None
        )
    except (json.JSONDecodeError, KeyError) as e:
        log.warning(f"Failed to parse generation info: {e}")
        return GenerationInfo(number=None, path=None)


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


def cancel_rollback_timers(
    target_host: Host, safe_mode_timers: tuple[str, ...] | None
) -> None:
    """Cancel any active rollback timers.

    Args:
        target_host: Host connection to run cancellation on
        safe_mode_timers: Timer names to cancel

    Raises:
        ClanError: If critical failure in timer cancellation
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
            cancel_timer_result = target_host.run(
                cancel_cmd,
                RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
            )
            if cancel_timer_result.returncode == 0:
                log.debug(f"Cancelled timer: {timer_name}")
            else:
                log.debug(
                    f"Could not cancel timer {timer_name} (may have already fired)"
                )
        except (ConnectionError, TimeoutError) as e:
            log.debug(f"Network error cancelling timer {timer_name}: {e}")
        except Exception as e:
            log.warning(f"Unexpected error cancelling timer {timer_name}: {e}")


def build_deployment_command(
    deployment: DeploymentContext,
) -> tuple[list[str], list[str]]:
    """Build the deployment command for nixos-rebuild or darwin-rebuild.

    Args:
        deployment: Deployment context containing all necessary parameters.

    Returns:
        Tuple of (deployment command, nix options).

    Raises:
        ClanError: If machine class is not supported
    """
    # Validate machine class is supported
    if deployment.machine._class_ not in ["nixos", "darwin"]:
        msg = f"Unsupported machine class: {deployment.machine._class_}. Supported: nixos, darwin"
        raise ClanError(msg)

    nix_options = (
        deployment.machine.flake.nix_options
        if deployment.machine.flake.nix_options
        else []
    )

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
        f"{deployment.path}#{deployment.machine.name}",
    ]

    if deployment.machine._class_ == "nixos":
        nix_options += [
            "--fast",
            "--build-host",
            "",
        ]

        if not deployment.target_is_build_host:
            nix_options += ["--target-host", deployment.target_host.target]

            if deployment.target_host.user != "root":
                nix_options += ["--use-remote-sudo"]

        # Safe mode: use 'test' instead of 'switch' for phase 1. Phase 2 will enable the generation using 'boot' when ssh verification is confirmed
        if deployment.safe_mode and isinstance(deployment.target_host, Remote):
            switch_cmd = ["nixos-rebuild", "test", *nix_options]
        else:
            switch_cmd = ["nixos-rebuild", "switch", *nix_options]
    elif deployment.machine._class_ == "darwin":
        # use absolute path to darwin-rebuild
        # Darwin doesn't support safe mode right now- need to research darwin-rebuild flags
        switch_cmd = [
            "/run/current-system/sw/bin/darwin-rebuild",
            "switch",
            *nix_options,
        ]
    else:
        msg = f"Unsupported machine class: {deployment.machine._class_}"
        raise ClanError(msg)

    return switch_cmd, nix_options


def _parse_timer_id_from_output(output: str) -> tuple[str | None, str | None]:
    """Parse timer ID and name from clan-rollback output.

    Returns:
        Tuple of (timer_name, timer_id) or (None, None) if parsing fails.
    """
    if not output:
        return None, None

    lines = output.splitlines()
    timer_lines = [line for line in lines if line.startswith("[TIMER_ID] ")]

    if not timer_lines:
        log.warning("No [TIMER_ID] found in rollback script output")
        return None, None

    if len(timer_lines) > 1:
        log.warning(f"Multiple timer IDs found, using first: {timer_lines}")

    timer_name = timer_lines[0].replace("[TIMER_ID] ", "").strip()

    # Extract timer_id from the full name (clan-rollback-{timer_id})
    if not timer_name.startswith("clan-rollback-"):
        log.warning(f"Invalid timer name format: {timer_name!r}")
        return None, None

    timer_id = timer_name.replace("clan-rollback-", "")
    log.debug(f"Extracted timer: {timer_name} (ID: {timer_id})")
    return timer_name, timer_id


def _schedule_rollback_timer(
    target_host_root: Host,
    generation_path: str | None,
    rollback_minutes: int,
) -> tuple[str | None, str | None]:
    """Schedule a rollback timer on the target host.

    Returns:
        Tuple of (timer_name, timer_id) or (None, None) if scheduling fails.
    """
    cmd = [
        "clan-rollback",
        "--action",
        "schedule",
        "--rollback-minutes",
        str(rollback_minutes),
    ]

    # Add generation path if valid
    if generation_path and generation_path.startswith("/nix/store/"):
        cmd.extend(["--pre-deploy-generation", generation_path])
    elif generation_path:
        log.warning(f"Invalid generation path, skipping: {generation_path}")

    result = target_host_root.run(
        cmd,
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    if result.returncode != 0:
        log.warning("Failed to schedule rollback timer")
        return None, None

    try:
        return _parse_timer_id_from_output(result.stdout)
    except Exception as e:
        log.warning(f"Error parsing rollback output: {e}")
        return None, None


def initialize_safe_mode(
    machine: Machine,
    target_host: Remote | LocalHost,
    target_host_root: Host,
    rollback_timer: int,
) -> SafeModeInitResult:
    """Initialize safe mode with rollback timer and pre-deployment generation capture.

    Args:
        machine: The Machine instance.
        target_host: The target host connection.
        target_host_root: The target host with root privileges.
        rollback_timer: Minutes before automatic rollback.

    Returns:
        SafeModeInitResult with generation info and optional timer details.
    """
    # Clean up stale timers
    target_host_root.run(
        ["clan-rollback", "--action", "cleanup"],
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    # Get current generation
    current_generation = get_pre_deployment_generation(target_host_root)

    # Log deployment mode
    log.info(
        "Safe mode active. Using two-phase deployment: "
        "'nixos-rebuild test' followed by 'nixos-rebuild boot' after verification."
    )

    # Display current generation info
    if current_generation.number:
        log.info(f"Current generation: #{current_generation.number}")
    if current_generation.path:
        log.info(f"Current system: {Path(current_generation.path).name}")

    # Validate timer minutes
    try:
        rollback_timer = validate_rollback_timer(rollback_timer)
    except ValueError as e:
        log.warning(f"Invalid rollback timer: {e}. Using default of 5 minutes.")
        rollback_timer = 5

    # Schedule rollback timer
    log.debug(f"Scheduling rollback timer ({rollback_timer} minutes)...")
    timer_name, timer_id = _schedule_rollback_timer(
        target_host_root,
        current_generation.path,
        rollback_timer,
    )

    # Create result
    result = SafeModeInitResult(
        generation=current_generation,
        timer_name=timer_name,
        timer_id=timer_id,
    )

    if result.has_timer:
        log.info(f"Rollback timer scheduled: {timer_name} ({rollback_timer} min)")
    else:
        log.warning(
            "Failed to schedule rollback timer. Proceeding without timer tracking."
        )

    return result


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
    deployment_result = build_host.run(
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
        deployment_result.returncode == 0
        and machine._class_ == "nixos"
        and safe_mode
        and isinstance(target_host, Remote)
    ):
        # Extract the deployed generation from nixos-rebuild output
        match = re.search(
            r"/nix/store/[a-z0-9]+-nixos-system-[^\s]+", deployment_result.stdout
        )
        if match:
            deployed_generation = match.group(0)
            log.debug(f"Expected deployed generation: {deployed_generation}")

    if is_async_cancelled():
        # Cancel any active rollback timers before returning
        if safe_mode and safe_mode_timers:
            log.info("Cancelling rollback timers due to cancellation...")
            cancel_rollback_timers(target_host_root, safe_mode_timers)
        return deployment_result, None

    # retry nixos-rebuild switch if the first attempt failed
    if deployment_result.returncode != 0:
        # Hint user to --upload-inputs on issues with flake inputs
        if "… while fetching the input" in deployment_result.stderr:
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
        deployment_result = build_host.run(
            ["nixos--rebuild", "test", *nix_options] if is_mobile else switch_cmd,
            RunOpts(
                log=Log.BOTH,
                msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
                needs_user_terminal=True,
            ),
            extra_env=remote_env,
        )

    return deployment_result, deployed_generation


def check_timer_status(target_host_root: Host, timer_id: str) -> bool:
    """Check if rollback timer has fired.

    Args:
        target_host_root: Host with root privileges
        timer_id: The timer ID to check

    Returns:
        True if timer has fired, False otherwise
    """
    service_name = f"clan-rollback-{timer_id}.service"

    # Check service status using systemctl show
    status_cmd = [
        "systemctl",
        "show",
        service_name,
        "--property=ActiveState,SubState,Result,ExecMainExitTimestamp",
    ]

    status_result = target_host_root.run(
        status_cmd,
        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
    )

    if not status_result.stdout:
        log.debug(f"Timer {service_name} status check returned no output")
        return False

    # Parse systemd properties into a dictionary
    properties = dict(
        line.split("=", 1)
        for line in status_result.stdout.strip().split("\n")
        if "=" in line
    )

    active_state = properties.get("ActiveState", "")
    exit_timestamp = properties.get("ExecMainExitTimestamp", "")

    # Timer has fired if it's inactive/failed and has a valid exit timestamp
    has_valid_timestamp = exit_timestamp and exit_timestamp not in ("", "n/a")
    timer_fired = active_state in ["inactive", "failed"] and has_valid_timestamp

    if timer_fired:
        log.info(
            f"Timer {timer_id} has fired: ActiveState={active_state}, "
            f"SubState={properties.get('SubState', '')}, Result={properties.get('Result', '')}"
        )
        return True

    # If service is still active, it hasn't fired yet
    if active_state == "active":
        log.debug(
            f"Timer {timer_id} is still active (SubState={properties.get('SubState', '')})"
        )
        return False

    # Service doesn't exist or is in unknown state
    log.debug(
        f"Timer {timer_id} state unclear: "
        f"ActiveState={active_state}, SubState={properties.get('SubState', '')}"
    )
    return False


def detect_rollback(
    timer_fired: bool,
    timer_id: str | None,
    current_gen_path: str | None,
    pre_deploy_gen_path: str | None,
) -> tuple[bool, str]:
    """Detect if rollback occurred based on timer and generation status.

    Args:
        timer_fired: Whether the rollback timer has fired
        timer_id: The timer ID (if available)
        current_gen_path: Current generation path
        pre_deploy_gen_path: Pre-deployment generation path

    Returns:
        Tuple of (detected: bool, reason: str)
    """
    if timer_fired:
        log.info("Rollback timer has fired - system has been restored")
        return (True, "Timer fired")

    if not current_gen_path or not pre_deploy_gen_path:
        log.warning("Could not verify deployment status - proceeding cautiously")
        return (False, "Missing generation info")

    if current_gen_path == pre_deploy_gen_path:
        if timer_id is None:
            log.warning(
                "System path unchanged after deployment - possible rollback or no changes needed"
            )
            return (False, "No timer ID available")
        # Path unchanged could mean rollback already completed or no changes
        log.warning(
            "System path unchanged after deployment - rollback may have occurred"
        )
        return (False, "Path unchanged - possible rollback")
    log.debug("Deployment active: running new configuration")
    log.debug(f"  Pre-deployment:  {pre_deploy_gen_path}")
    log.debug(f"  Current:         {current_gen_path}")
    return (False, "Deployment active")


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
    # Strategy 1: Verify by exact path match
    if deployed_generation and final_gen_info.path == deployed_generation:
        log.info("Deployment verified: system is running expected configuration")
        log.debug(f"  Expected: {deployed_generation}")
        log.debug(f"  Current:  {final_gen_info.path}")
        return True

    # Strategy 2: Check if redeploying same configuration
    same_path = final_gen_info.path == pre_deploy_gen_info.path
    if same_path and deployed_generation == pre_deploy_gen_info.path:
        log.info("Configuration already up to date (redeploying same configuration)")
        return True

    # Strategy 3: Verify by generation number progression
    if not (pre_deploy_gen_info.number and final_gen_info.number):
        log.warning("Cannot verify deployment: generation numbers unavailable")
        return False

    try:
        pre_num = int(pre_deploy_gen_info.number)
        final_num = int(final_gen_info.number)
    except ValueError:
        log.warning("Could not parse generation numbers")
        return False

    # Generation advanced - success
    if final_num > pre_num:
        log.info(
            f"Generation updated: #{pre_deploy_gen_info.number} → #{final_gen_info.number}"
        )
        return True

    # Generation unchanged - check if this was expected
    if final_num == pre_num:
        if deployed_generation == pre_deploy_gen_info.path:
            log.info("Configuration already up to date (no changes needed)")
            return True
        log.warning("Generation number did not advance after deployment")
        log.warning(f"  Pre-deploy:  generation #{pre_deploy_gen_info.number}")
        log.warning(f"  Final:       generation #{final_gen_info.number}")
        return False

    # Generation went backwards - rollback detected
    log.warning("Generation number went backwards - rollback detected")
    log.warning(f"  Pre-deploy:  generation #{pre_deploy_gen_info.number}")
    log.warning(f"  Final:       generation #{final_gen_info.number}")
    return False


def _handle_rollback_detected(deployment: SafeDeploymentContext, message: str) -> None:
    """Handle rollback detection by canceling timers and raising error."""
    if deployment.safe_mode_timers:
        cancel_rollback_timers(deployment.target_host_root, deployment.safe_mode_timers)
    raise ClanError(message)


def _verify_connectivity_phase(deployment: SafeDeploymentContext) -> None:
    """Phase 1: Verify connectivity after test deployment."""
    from clan_lib.network.check import check_machine_connectivity

    log.debug(
        f"Verifying connectivity to {deployment.target_host.target} (timeout: {CONNECTIVITY_TIMEOUT}s)..."
    )
    check_machine_connectivity(
        remote=cast(Remote, deployment.target_host),
        timeout=CONNECTIVITY_TIMEOUT,
        initial_delay=CONNECTIVITY_INITIAL_DELAY,
        retry_interval=CONNECTIVITY_RETRY_INTERVAL,
    )
    log.debug("Connectivity verified. Checking generation status...")


def _check_rollback_status(
    deployment: SafeDeploymentContext, current_gen_info: GenerationInfo
) -> tuple[bool, str]:
    """Check if a rollback has occurred."""
    # Check if rollback timer fired
    timer_fired = False
    if deployment.timer_id:
        timer_fired = check_timer_status(
            deployment.target_host_root, deployment.timer_id
        )
        if timer_fired:
            log.debug(f"Rollback timer {deployment.timer_id} has fired")

    # Detect rollback
    return detect_rollback(
        timer_fired,
        deployment.timer_id,
        current_gen_info.path,
        deployment.pre_deploy_generation.path
        if deployment.pre_deploy_generation
        else None,
    )


def _make_deployment_permanent(deployment: SafeDeploymentContext) -> GenerationInfo:
    """Phase 2: Make deployment permanent with nixos-rebuild boot after ssh connectivety is conectivity."""
    log.info("Making deployment permanent...")

    # Phase 2: Run nixos-rebuild boot to make it permanent
    boot_cmd = ["nixos-rebuild", "boot", *deployment.nix_options]
    remote_env = deployment.build_host.nix_ssh_env(control_master=False)
    boot_ret = deployment.build_host.run(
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
        if deployment.safe_mode_timers:
            log.info("Cancelling rollback timers due to boot failure...")
            cancel_rollback_timers(
                deployment.target_host_root, deployment.safe_mode_timers
            )
        msg = "Phase 2 (nixos-rebuild boot) failed"
        raise ClanError(msg)

    # Get final generation after boot
    return get_pre_deployment_generation(deployment.target_host_root)


def _verify_unchanged_path_rollback(
    deployment: SafeDeploymentContext, current_gen_info: GenerationInfo
) -> None:
    """Handle case where system path is unchanged after deployment."""
    log.warning("System path unchanged after nixos-rebuild test")
    log.warning("This likely indicates a rollback - checking more thoroughly...")

    if deployment.timer_id:
        timer_fired_recheck = check_timer_status(
            deployment.target_host_root, deployment.timer_id
        )
        if timer_fired_recheck:
            log.error("Rollback confirmed via journal - aborting deployment")
            _handle_rollback_detected(
                deployment,
                "Rollback detected - system restored to previous configuration",
            )

    # Even if we can't confirm via journal, don't proceed if path unchanged
    log.warning("Cannot confirm deployment succeeded - system path unchanged")
    log.warning(
        "Likely rollback occurred - aborting to prevent invalid boot generation"
    )
    _handle_rollback_detected(
        deployment,
        "Likely rollback detected - system configuration unchanged after test",
    )


def verify_and_finalize_safe_deployment(deployment: SafeDeploymentContext) -> None:
    """Verify connectivity and finalize safe mode deployment.

    This function performs two phases:
    1. Verify connectivity and check for rollbacks after test deployment
    2. Make deployment permanent if verification succeeds
    """
    # Early return if no pre-deployment info
    if not deployment.pre_deploy_generation:
        log.warning("No pre-deployment generation info available")
        return

    log.debug("Phase 1 completed. Verifying connectivity before making permanent...")

    try:
        # Phase 1: Run all verification checks
        _run_verification_phase(deployment)

        # Phase 2: Make deployment permanent
        _finalize_deployment(deployment)

        log.info("Deployment completed successfully.")

    except ClanError as rollback_err:
        # Re-raise non-rollback errors
        error_msg = str(rollback_err).lower()
        if "rollback" not in error_msg and "restored" not in error_msg:
            raise

        # Rollback was detected and handled correctly
        log.info("Rollback was successfully detected and deployment was aborted")
        log.info("System remains in safe state at previous generation")
        raise

    except (ConnectionError, TimeoutError) as e:
        _handle_connectivity_failure(deployment, e)

    except Exception as e:
        _handle_verification_error(deployment, e)


def _run_verification_phase(deployment: SafeDeploymentContext) -> None:
    """Run Phase 1: Verify connectivity and check for rollbacks."""
    # We know pre_deploy_generation is not None from the caller's check
    assert deployment.pre_deploy_generation is not None

    # Verify SSH connectivity
    _verify_connectivity_phase(deployment)

    # Get current generation to detect rollback
    current_gen_info = get_pre_deployment_generation(deployment.target_host_root)

    if current_gen_info.number:
        log.info(f"Post-deployment generation: #{current_gen_info.number}")

    # Check for rollback
    rollback_detected, rollback_reason = _check_rollback_status(
        deployment, current_gen_info
    )

    if rollback_detected:
        _handle_rollback_detected(
            deployment,
            "Rollback completed - system has been restored to the previous stable configuration.",
        )

    # Verify deployment was successful
    deployment_success = verify_deployment_success(
        deployment.deployed_generation,
        current_gen_info,
        deployment.pre_deploy_generation,
    )

    if not deployment_success:
        # Check if this is an unchanged path scenario
        if current_gen_info.path == deployment.pre_deploy_generation.path:
            _verify_unchanged_path_rollback(deployment, current_gen_info)

        # Other failure scenario
        log.error("Deployment verification failed")
        _handle_rollback_detected(deployment, "Deployment verification failed")

    # Log verification status
    if deployment_success:
        log.info("Deployment verified successfully, proceeding to make permanent...")
    else:
        log.info("Deployment appears successful, proceeding to make permanent...")


def _finalize_deployment(deployment: SafeDeploymentContext) -> None:
    """Run Phase 2: Cancel timers and make deployment permanent."""
    # We know pre_deploy_generation is not None from the caller's check
    assert deployment.pre_deploy_generation is not None

    # Cancel rollback timer
    if deployment.safe_mode_timers:
        cancel_rollback_timers(deployment.target_host_root, deployment.safe_mode_timers)
        log.debug("Rollback timer cancelled successfully.")

    # Make deployment permanent
    final_gen_info = _make_deployment_permanent(deployment)

    if final_gen_info.number:
        log.info(f"Final generation after boot: #{final_gen_info.number}")

    # Check for unexpected rollback during boot phase
    if final_gen_info.path == deployment.pre_deploy_generation.path:
        log.error(
            "System reverted to pre-deployment state after boot - rollback occurred"
        )
        msg = "Deployment was rolled back after boot phase"
        raise ClanError(msg)

    # Final verification
    deployment_verified = verify_deployment_success(
        deployment.deployed_generation,
        final_gen_info,
        deployment.pre_deploy_generation,
    )

    if not deployment_verified:
        msg = "Deployment failed - system generation was not updated as expected"
        raise ClanError(msg)


def _handle_connectivity_failure(
    deployment: SafeDeploymentContext, error: Exception
) -> None:
    """Handle connectivity failures during deployment verification."""
    log.error(f"Connectivity verification failed: {error}")
    # Provide clear information about what's happening
    recovery_msg = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DEPLOYMENT VERIFICATION FAILED - AUTOMATIC ROLLBACK ACTIVE

Connection lost to: {deployment.target_host.target}
Rollback in ~{deployment.rollback_timer} minutes to previous generation

Next steps:
  1. Wait {deployment.rollback_timer + 1} minutes for rollback
  2. Reconnect: ssh {deployment.target_host.target}
  3. Check logs: journalctl -u 'clan-rollback-{deployment.timer_id or "*"}'

The deployment was NOT made permanent. Machine will auto-recover.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
    log.error(recovery_msg)

    # Raise a proper exception to indicate deployment failure
    error_msg = (
        f"Deployment verification failed - connection lost to {deployment.target_host.target}. "
        f"Automatic rollback will occur in ~{deployment.rollback_timer} minutes."
    )
    raise ClanError(error_msg) from error


def _handle_verification_error(
    deployment: SafeDeploymentContext, error: Exception
) -> None:
    """Handle errors that occur during deployment verification."""
    # Check if this is a rollback-related error
    error_msg = str(error).lower()
    if "rollback" in error_msg or "restored" in error_msg:
        log.info(
            "Deployment verification stopped: Rollback has restored system to previous state"
        )
        # Don't try to cancel timers if rollback occurred - this will happen on the target automatically
        raise

    # Check if this is a deployment failure (not rollback)
    if "generation was not updated" in error_msg or "did not advance" in error_msg:
        log.warning("Deployment verification failed - checking for rollback")
        # Check if timer fired to determine if it was a rollback
        if deployment.timer_id and check_timer_status(
            deployment.target_host_root, deployment.timer_id
        ):
            log.info("Rollback timer fired - system restored to previous configuration")
            rollback_msg = "Deployment rolled back to previous stable configuration"
            raise ClanError(rollback_msg) from error
        # Not a rollback, just a failure
        log.error("Deployment failed without rollback")
        if deployment.safe_mode_timers:
            log.info("Cancelling rollback timers...")
            cancel_rollback_timers(
                deployment.target_host_root, deployment.safe_mode_timers
            )
        raise

    # Other unexpected errors
    log.error(f"Unexpected error during deployment verification: {error}")
    if deployment.safe_mode_timers:
        log.info("Cancelling rollback timers due to unexpected error...")
        cancel_rollback_timers(deployment.target_host_root, deployment.safe_mode_timers)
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

        # Create deployment context
        # Check if we're building on the same host we're deploying to
        building_on_target = _build_host == _target_host

        deployment_config = DeploymentContext(
            machine=machine,
            target_host=target_host,
            target_host_root=target_host_root,
            build_host=_build_host,
            path=path,
            safe_mode=can_use_safe_mode,
            target_is_build_host=building_on_target,
        )

        switch_cmd, nix_options = build_deployment_command(deployment_config)
        deployment_config.nix_options = nix_options

        # If we build on the target host, we need to become root for building.
        # We are not using --use-remote-sudo here, so that our sudo ask proxy work: https://git.clan.lol/clan/clan-core/pulls/3642
        # We can't do that yet, when a build host is specified.
        if building_on_target:
            deployment_config.build_host = target_host_root

        # Initialize safe mode if applicable
        safe_mode_result = None
        safe_mode_timers = None

        if can_use_safe_mode:
            safe_mode_result = initialize_safe_mode(
                machine=machine,
                target_host=target_host,
                target_host_root=target_host_root,
                rollback_timer=rollback_timer,
            )
            safe_mode_timers = (
                (safe_mode_result.timer_name,) if safe_mode_result.timer_name else None
            )

        # Execute deployment
        deployment_result, deployed_generation = execute_deployment(
            switch_cmd=switch_cmd,
            build_host=deployment_config.build_host,
            machine=machine,
            nix_options=nix_options,
            safe_mode=can_use_safe_mode,
            target_host=target_host,
            target_host_root=target_host_root,
            safe_mode_timers=safe_mode_timers,
        )

        # Safe mode: Phase 2 - Verify connectivity and make deployment permanent
        if can_use_safe_mode and deployment_result.returncode == 0 and safe_mode_result:
            deployment = SafeDeploymentContext(
                machine=machine,
                target_host=target_host,
                target_host_root=target_host_root,
                build_host=_build_host,
                nix_options=nix_options,
                safe_mode_timers=safe_mode_timers,
                timer_id=safe_mode_result.timer_id,
                pre_deploy_generation=safe_mode_result.generation,
                rollback_timer=rollback_timer,
                deployed_generation=deployed_generation,
            )
            verify_and_finalize_safe_deployment(deployment)
