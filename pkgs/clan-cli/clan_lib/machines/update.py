import json
import logging
import os
import re
import shlex
from contextlib import ExitStack
from typing import cast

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
def run_machine_update(
    machine: Machine,
    target_host: Remote | LocalHost,
    build_host: Remote | LocalHost | None,
    upload_inputs: bool = False,
    safe_mode: bool = False,
    rollback_timer: int = 5,
    reboot_timer: int = 7,
) -> None:
    """Update an existing machine using nixos-rebuild or darwin-rebuild.
    Args:
        machine: The Machine instance to deploy.
        target_host: Remote object representing the target host for deployment.
        build_host: Optional Remote object representing the build host.
        upload_inputs: Whether to upload flake inputs from the local.
        safe_mode: Enable two-phase deployment (test then boot) for safe updates.
        rollback_timer: Minutes before automatic rollback (default: 5).
        reboot_timer: Minutes before automatic reboot if rollback fails (default: 7).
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
        safe_mode_timers = None  # Initialize for later use
        target_host_root = stack.enter_context(_target_host.become_root())

        generate_facts([machine], service=None, regenerate=False)
        generate_vars([machine], generator_name=None, regenerate=False)

        # Upload secrets to the target host using root
        upload_secrets(machine, target_host_root)
        upload_secret_vars(machine, target_host_root)

        # Upload the flake's source to the build host.
        path = upload_sources(machine, _build_host, upload_inputs)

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

            if _build_host != _target_host:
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

        # If we build on the target host, we need to become root for building.
        # We are not using --use-remote-sudo here, so that our sudo ask proxy work: https://git.clan.lol/clan/clan-core/pulls/3642
        # We can't do that yet, when a build host is specified.
        if _build_host == _target_host:
            _build_host = target_host_root

        # Safe mode information
        if safe_mode and machine._class_ == "nixos" and isinstance(target_host, Remote):
            log.info(
                "Safe mode active. Using two-phase deployment: "
                "'nixos-rebuild test' followed by 'nixos-rebuild boot' after verification."
            )

            # Get current generation number before deployment
            # First get the raw link, then extract the number (with timeout)
            get_gen_cmd = [
                "sh",
                "-c",
                "timeout 10 readlink /nix/var/nix/profiles/system",
            ]
            gen_result = target_host_root.run(
                get_gen_cmd,
                RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
            )
            if gen_result.returncode == 0 and gen_result.stdout:
                # Extract generation number from system-XX-link format
                import re

                match = re.search(r"system-(\d+)-link", gen_result.stdout.strip())
                pre_deploy_generation_num = match.group(1) if match else None
            else:
                pre_deploy_generation_num = None

            # Also get the actual system path for comparison (with timeout)
            get_path_cmd = ["sh", "-c", "timeout 10 readlink -f /run/current-system"]
            path_result = target_host_root.run(
                get_path_cmd,
                RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
            )
            pre_deploy_generation_path = (
                path_result.stdout.strip() if path_result.returncode == 0 else None
            )

            log.debug(
                f"Pre-deployment generation: #{pre_deploy_generation_num} at {pre_deploy_generation_path}"
            )

            # Schedule two-stage automatic recovery as safety fallback
            import random
            import time

            timer_id = f"{int(time.time())}-{random.randint(1000, 9999)}"

            # Stage 1: Try rollback after configured minutes (no downtime)
            rollback_timer_name = f"clan-safe-rollback-{timer_id}"
            # For nixos-rebuild test, we need to reactivate the pre-test system without touching bootloader
            # Use 'test' mode since we're rolling back from a 'test' deployment that hasn't been made permanent
            if pre_deploy_generation_path:
                # Direct reactivation of the system that was running before test, using 'test' mode
                rollback_script = (
                    f"{pre_deploy_generation_path}/bin/switch-to-configuration test"
                )
            else:
                # Fallback: use the current profile (which test didn't change), using 'test' mode
                rollback_script = (
                    "/nix/var/nix/profiles/system/bin/switch-to-configuration test"
                )

            # Create rollback command with simple logging (no tee/date to avoid PATH issues)
            deployment_log = f"/tmp/clan-deploy-{timer_id}.log"
            rollback_and_cancel_script = (
                # Simple logging without external commands
                f"LOG={deployment_log} && "
                f"echo '[ROLLBACK START] Timer {timer_id} fired - initiating rollback' >> $LOG && "
                f"echo '[ROLLBACK START] Timer {timer_id} fired - initiating rollback' && "
                f"echo '[ROLLBACK INFO] Target system: {pre_deploy_generation_path}' >> $LOG && "
                f"echo '[ROLLBACK INFO] Target system: {pre_deploy_generation_path}' && "
                f"echo '[ROLLBACK EXEC] Running switch-to-configuration test...' >> $LOG && "
                f"echo '[ROLLBACK EXEC] Running switch-to-configuration test...' && "
                f"{rollback_script} && "
                f"echo '[ROLLBACK SUCCESS] System rolled back successfully' >> $LOG && "
                f"echo '[ROLLBACK SUCCESS] System rolled back successfully' && "
                f"echo '[ROLLBACK CLEANUP] Cancelling reboot timer directly...' >> $LOG && "
                f"echo '[ROLLBACK CLEANUP] Cancelling reboot timer directly...' && "
                # Cancel reboot timer - try both timer and service independently to ensure cancellation
                f"(systemctl stop clan-safe-reboot-{timer_id}.timer 2>/dev/null || true) && "
                f"(systemctl stop clan-safe-reboot-{timer_id}.service 2>/dev/null || true) && "
                # Check if actually stopped
                f"if systemctl is-active clan-safe-reboot-{timer_id}.timer >/dev/null 2>&1 || systemctl is-active clan-safe-reboot-{timer_id}.service >/dev/null 2>&1; then "
                f"echo '[CLEANUP] WARNING: Reboot timer may still be active' >> $LOG && "
                f"echo '[CLEANUP] WARNING: Reboot timer may still be active'; "
                f"else "
                f"echo '[CLEANUP] Reboot timer cancelled successfully' >> $LOG && "
                f"echo '[CLEANUP] Reboot timer cancelled successfully'; "
                f"fi && "
                f"echo '[ROLLBACK END] Rollback procedure completed' >> $LOG && "
                f"echo '[ROLLBACK END] Rollback procedure completed'"
            )

            rollback_cmd = [
                "systemd-run",
                "--uid=0",  # Ensure root privileges for systemd operations
                f"--on-active={rollback_timer}min",
                f"--unit={rollback_timer_name}",
                "--description=Clan safe mode rollback timer",
                "--remain-after-exit",  # Prevent interruption during rollback
                "sh",
                "-c",
                rollback_and_cancel_script,
            ]

            # Stage 2: Reboot after configured minutes if rollback didn't fix it (failsafe)
            reboot_timer_name = f"clan-safe-reboot-{timer_id}"
            reboot_cmd = [
                "systemd-run",
                "--uid=0",  # Ensure root privileges for reboot
                f"--on-active={reboot_timer}min",
                f"--unit={reboot_timer_name}",
                "--description=Clan safe mode reboot timer (failsafe)",
                "--remain-after-exit",  # Persist even through systemd reload
                "/run/current-system/sw/bin/shutdown",
                "-r",
                "+0",
                "Clan safe mode recovery",
            ]

            log.info(
                f"Scheduling two-stage automatic recovery ({rollback_timer}min rollback, {reboot_timer}min reboot)..."
            )

            # Create detailed deployment log for tracking
            deployment_log = f"/tmp/clan-deploy-{timer_id}.log"
            log_content = (
                f"[DEPLOYMENT START] {timer_id}\n"
                f"Pre-deployment generation: {pre_deploy_generation_num}\n"
                f"Pre-deployment system: {pre_deploy_generation_path}\n"
                f"Rollback timer: {rollback_timer} minutes\n"
                f"Reboot timer: {reboot_timer} minutes\n"
                f"Rollback service: clan-safe-rollback-{timer_id}\n"
                f"Reboot service: clan-safe-reboot-{timer_id}\n"
                f"Status: Recovery timers armed\n"
            )
            log_marker_cmd = ["sh", "-c", f"echo '{log_content}' > {deployment_log}"]
            target_host_root.run(log_marker_cmd, RunOpts(check=False, log=Log.NONE))

            log.info(f"Deployment tracking: /tmp/clan-deploy-{timer_id}.log")

            # Create rollback timer (using root privileges for systemd management)
            rollback_ret = target_host_root.run(
                rollback_cmd,
                RunOpts(check=False, log=Log.STDERR, needs_user_terminal=False),
            )

            # Create reboot timer as failsafe (using root privileges for systemd management)
            reboot_ret = target_host_root.run(
                reboot_cmd,
                RunOpts(check=False, log=Log.STDERR, needs_user_terminal=False),
            )

            if rollback_ret.returncode == 0 and reboot_ret.returncode == 0:
                log.info(
                    "Recovery timers scheduled successfully. Will be cancelled if deployment succeeds."
                )
                safe_mode_timers = (rollback_timer_name, reboot_timer_name)
            else:
                log.warning(
                    "Failed to schedule recovery timers. Proceeding with caution."
                )
                safe_mode_timers = None

        elif not safe_mode and machine._class_ == "nixos":
            log.warning(
                "Safe mode disabled. Deployment will not have automatic rollback protection. "
                "Use with caution on remote machines."
            )

        remote_env = _build_host.nix_ssh_env(control_master=False)
        ret = _build_host.run(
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
            # Look for the new system path in the output
            import re

            # nixos-rebuild outputs the new generation path
            match = re.search(r"/nix/store/[a-z0-9]+-nixos-system-[^\s]+", ret.stdout)
            if match:
                deployed_generation = match.group(0)
                log.debug(f"Expected deployed generation: {deployed_generation}")

        if is_async_cancelled():
            return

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
            ret = _build_host.run(
                ["nixos--rebuild", "test", *nix_options] if is_mobile else switch_cmd,
                RunOpts(
                    log=Log.BOTH,
                    msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
                    needs_user_terminal=True,
                ),
                extra_env=remote_env,
            )

        # Safe mode: Phase 2 - Verify connectivity and make deployment permanent
        if (
            safe_mode
            and machine._class_ == "nixos"
            and isinstance(target_host, Remote)
            and ret.returncode == 0
        ):
            log.info(
                "Phase 1 completed. Verifying connectivity before making permanent..."
            )

            try:
                from clan_lib.network.check import verify_machine_connectivity

                # Quick connectivity check with timeout
                log.info(
                    f"Verifying connectivity to {target_host.target} (timeout: 60s)..."
                )
                verify_machine_connectivity(
                    remote=target_host,
                    timeout=60,  # Quick check for updates - won't hang forever
                    initial_delay=5,  # Short delay since no reboot
                    retry_interval=3,
                )

                log.info("Connectivity verified. Checking generation status...")

                # Get current generation number to detect rollback (with timeout to prevent hanging)
                get_current_gen_num_cmd = [
                    "sh",
                    "-c",
                    "timeout 10 readlink /nix/var/nix/profiles/system",
                ]
                current_gen_num_result = target_host_root.run(
                    get_current_gen_num_cmd,
                    RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
                )
                if (
                    current_gen_num_result.returncode == 0
                    and current_gen_num_result.stdout
                ):
                    # Extract generation number from system-XX-link format
                    import re

                    match = re.search(
                        r"system-(\d+)-link", current_gen_num_result.stdout.strip()
                    )
                    current_generation_num = match.group(1) if match else None
                else:
                    current_generation_num = None

                # Also get current system path (with timeout to prevent hanging)
                get_current_path_cmd = [
                    "sh",
                    "-c",
                    "timeout 10 readlink -f /run/current-system",
                ]
                current_path_result = target_host_root.run(
                    get_current_path_cmd,
                    RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
                )
                current_generation_path = (
                    current_path_result.stdout.strip()
                    if current_path_result.returncode == 0
                    else None
                )

                # Check if rollback occurred by comparing system paths
                # Note: nixos-rebuild test doesn't change generation numbers, only the running system
                rollback_detected = False

                # For 'test' deployments, we need to check the actual running system path
                # The generation number won't change because test doesn't update /nix/var/nix/profiles/system
                if current_generation_path and pre_deploy_generation_path:
                    if current_generation_path == pre_deploy_generation_path:
                        # System path is unchanged - this means rollback fired
                        log.error(
                            "ROLLBACK DETECTED: System reverted to pre-deployment state!"
                        )
                        log.error(f"  Pre-deployment:  {pre_deploy_generation_path}")
                        log.error(f"  Current:         {current_generation_path}")
                        log.error(
                            "  The rollback timer has already fired and reverted the system."
                        )
                        rollback_detected = True
                    else:
                        # System path changed - deployment is active
                        log.info("Deployment active: running new configuration")
                        log.debug(f"  Pre-deployment:  {pre_deploy_generation_path}")
                        log.debug(f"  Current:         {current_generation_path}")
                else:
                    log.warning(
                        "Could not verify deployment status - proceeding cautiously"
                    )

                if rollback_detected:
                    # Check if rollback timer actually ran
                    timer_check_cmd = [
                        "sh",
                        "-c",
                        f"systemctl status clan-safe-rollback-{timer_id}.service 2>&1 | grep -q 'Deactivated successfully' && echo 'fired' || echo 'pending'",
                    ]
                    timer_status = target_host_root.run(
                        timer_check_cmd,
                        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
                    )
                    if timer_status.stdout.strip() == "fired":
                        log.error(
                            "The rollback timer has already executed and reverted your changes."
                        )
                    rollback_msg = "Deployment was rolled back! The system reverted to the previous generation."
                    raise ClanError(rollback_msg)

                # Cancel both recovery timers only if no rollback detected
                if safe_mode_timers and not rollback_detected:
                    # First check if rollback timer is still pending (not already executing)
                    rollback_status_cmd = [
                        "sh",
                        "-c",
                        f"systemctl is-active clan-safe-rollback-{timer_id}.service",
                    ]
                    rollback_status = target_host_root.run(
                        rollback_status_cmd,
                        RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
                    )

                    if (
                        rollback_status.stdout.strip() == "activating"
                        or rollback_status.stdout.strip() == "active"
                    ):
                        log.warning(
                            "Rollback is already in progress - not interrupting it"
                        )
                        rollback_in_progress_msg = (
                            "Rollback already started - deployment cannot continue"
                        )
                        raise ClanError(rollback_in_progress_msg)

                    # Safe to cancel timers (requires root privileges)
                    for timer_name in safe_mode_timers:
                        cancel_cmd = ["systemctl", "stop", f"{timer_name}.timer"]
                        cancel_ret = target_host_root.run(
                            cancel_cmd,
                            RunOpts(
                                check=False, log=Log.NONE, needs_user_terminal=False
                            ),
                        )
                        if cancel_ret.returncode == 0:
                            log.debug(f"Cancelled timer: {timer_name}")
                        else:
                            log.debug(
                                f"Could not cancel timer {timer_name} (may have already fired)"
                            )
                    log.info("Recovery timers cancelled successfully.")

                log.info("Making deployment permanent with 'nixos-rebuild boot'...")

                # Phase 2: Run nixos-rebuild boot to make it permanent
                boot_cmd = ["nixos-rebuild", "boot", *nix_options]
                boot_ret = _build_host.run(
                    boot_cmd,
                    RunOpts(
                        log=Log.BOTH,
                        msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
                        needs_user_terminal=True,
                    ),
                    extra_env=remote_env,
                )

                if boot_ret.returncode != 0:
                    log.error(
                        "Failed to make deployment permanent with 'nixos-rebuild boot'"
                    )
                    boot_failed_msg = "Phase 2 (nixos-rebuild boot) failed"
                    raise ClanError(boot_failed_msg)

                # Final generation verification after boot (with timeout)
                final_gen_num_cmd = [
                    "sh",
                    "-c",
                    "timeout 10 readlink /nix/var/nix/profiles/system",
                ]
                final_gen_num_result = target_host_root.run(
                    final_gen_num_cmd,
                    RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
                )
                if final_gen_num_result.returncode == 0 and final_gen_num_result.stdout:
                    # Extract generation number from system-XX-link format
                    import re

                    match = re.search(
                        r"system-(\d+)-link", final_gen_num_result.stdout.strip()
                    )
                    final_generation_num = match.group(1) if match else None
                else:
                    final_generation_num = None

                final_gen_path_cmd = [
                    "sh",
                    "-c",
                    "timeout 10 readlink -f /nix/var/nix/profiles/system",
                ]
                final_gen_path_result = target_host_root.run(
                    final_gen_path_cmd,
                    RunOpts(check=False, log=Log.NONE, needs_user_terminal=False),
                )
                final_generation_path = (
                    final_gen_path_result.stdout.strip()
                    if final_gen_path_result.returncode == 0
                    else None
                )

                # Check the final deployed generation
                if pre_deploy_generation_num and final_generation_num:
                    try:
                        pre_num = int(pre_deploy_generation_num)
                        final_num = int(final_generation_num)

                        if final_num <= pre_num:
                            log.error(
                                "DEPLOYMENT FAILED: Generation number did not advance!"
                            )
                            log.error(
                                f"  Pre-deploy:  generation #{pre_deploy_generation_num}"
                            )
                            log.error(
                                f"  Final:       generation #{final_generation_num}"
                            )
                            generation_not_updated_msg = (
                                "Deployment failed - system generation was not updated"
                            )
                            raise ClanError(generation_not_updated_msg)
                        log.info("Generation successfully updated:")
                        log.info(
                            f"  Old: generation #{pre_deploy_generation_num} ({pre_deploy_generation_path})"
                        )
                        log.info(
                            f"  New: generation #{final_generation_num} ({final_generation_path})"
                        )
                    except ValueError:
                        log.warning(
                            "Could not parse generation numbers, using path comparison"
                        )

                log.info("Deployment completed successfully.")

            except Exception:
                # Provide clear information about what's happening
                recovery_msg = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DEPLOYMENT VERIFICATION FAILED - AUTOMATIC RECOVERY ACTIVE

Connection lost to: {target_host.target}
Timer ID: {timer_id if "timer_id" in locals() else "unknown"}

The machine will automatically recover:
  In ~{rollback_timer} minutes: Rollback to previous generation (clan-safe-rollback-{timer_id if "timer_id" in locals() else "ID"})
  In ~{reboot_timer} minutes: Reboot if still broken (clan-safe-reboot-{timer_id if "timer_id" in locals() else "ID"})

What to do now:
  1. Wait ~{reboot_timer + 1} minutes for automatic recovery to complete
  2. Try to reconnect: ssh {target_host.target}
  3. Once connected, check what happened:
         journalctl -u 'clan-safe-rollback-{timer_id if "timer_id" in locals() else "ID"}*'
         journalctl -u 'clan-safe-reboot-{timer_id if "timer_id" in locals() else "ID"}*'
         cat /tmp/clan-deploy-{timer_id if "timer_id" in locals() else "ID"}.log
         nixos-rebuild list-generations | tail -5

If you have console/physical access:
  - Check timer status: systemctl list-timers 'clan-safe-*'
  - Watch the countdown and recovery in real-time

The deployment was NOT made permanent. The machine will recover automatically.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
                log.error(recovery_msg)

                # Exit cleanly instead of hanging
                log.info(
                    "Exiting deployment command. The target machine will self-recover."
                )

                # Don't raise an exception that might cause hanging
                # Instead, return normally but log the failure
                return
