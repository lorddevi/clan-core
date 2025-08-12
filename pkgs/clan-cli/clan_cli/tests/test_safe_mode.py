"""Tests for safe mode deployment functionality."""

import argparse
from typing import Any
from unittest.mock import MagicMock, patch

from clan_cli.machines.update import register_update_parser
from clan_lib.machines.machines import Machine
from clan_lib.machines.update import run_machine_update
from clan_lib.ssh.remote import Remote


def test_safe_mode_cli_flags() -> None:
    """Test that safe mode CLI flags are properly parsed."""
    parser = argparse.ArgumentParser()
    register_update_parser(parser)

    # Test default behavior (safe mode enabled)
    args = parser.parse_args(["machine1"])
    assert hasattr(args, "no_safe_mode")
    assert args.no_safe_mode is False  # Safe mode is on by default

    # Test explicit disable
    args = parser.parse_args(["machine1", "--no-safe-mode"])
    assert args.no_safe_mode is True


def test_safe_mode_is_default() -> None:
    """Test that safe mode is enabled by default."""
    parser = argparse.ArgumentParser()
    register_update_parser(parser)

    # Parse without any safe mode flags
    args = parser.parse_args(["machine1"])

    # In the update command, safe_mode = not args.no_safe_mode
    # So if no_safe_mode is False (default), safe_mode should be True
    safe_mode = not args.no_safe_mode
    assert safe_mode is True


@patch("clan_lib.network.check.check_machine_connectivity")
@patch("clan_lib.machines.update.Host")
def test_safe_mode_uses_test_then_boot(mock_host_class: Any, mock_verify: Any) -> None:
    """Test that safe mode uses nixos-rebuild test then boot pattern."""
    # Setup mocks
    mock_build_host = MagicMock()

    # Mock the host connection context manager
    mock_host_class.return_value.__enter__.return_value = mock_build_host

    # Mock the target host (Remote object)
    mock_target = MagicMock(spec=Remote)
    mock_target.target = "user@host"
    mock_target.host_connection.return_value.__enter__.return_value = mock_build_host

    # Mock both build_host and target_host run methods
    mock_build_host.run.return_value = MagicMock(returncode=0, stderr="", stdout="")
    mock_build_host.become_root.return_value.__enter__.return_value = mock_build_host

    mock_machine = MagicMock(spec=Machine)
    mock_machine._class_ = "nixos"
    mock_machine.name = "test-machine"
    mock_machine.flake = MagicMock()
    mock_machine.flake.nix_options = []
    mock_machine.select.side_effect = Exception()  # Simulate no mobile workaround

    with patch("clan_lib.machines.update.upload_sources") as mock_upload:
        mock_upload.return_value = "/nix/store/test-path"

        with (
            patch("clan_lib.machines.update.generate_facts"),
            patch("clan_lib.machines.update.generate_vars"),
            patch("clan_lib.machines.update.upload_secrets"),
            patch("clan_lib.machines.update.upload_secret_vars"),
        ):
            # Call with safe_mode=True
            run_machine_update(
                machine=mock_machine,
                target_host=mock_target,
                build_host=None,
                upload_inputs=False,
                safe_mode=True,
            )

    # Verify the calls - check the build_host run calls
    calls = mock_build_host.run.call_args_list

    # Should have at least one call with 'test' command
    test_call_found = False
    boot_call_found = False

    for call in calls:
        args = call[0][0] if call[0] else []
        if "nixos-rebuild" in args and "test" in args:
            test_call_found = True
        if "nixos-rebuild" in args and "boot" in args:
            boot_call_found = True

    assert test_call_found, "nixos-rebuild test should be called in safe mode"
    assert boot_call_found, "nixos-rebuild boot should be called after verification"


@patch("clan_lib.machines.update.Host")
def test_unsafe_mode_uses_switch(mock_host_class: Any) -> None:
    """Test that unsafe mode uses nixos-rebuild switch directly."""
    # Setup mocks
    mock_build_host = MagicMock()

    # Mock the host connection context manager
    mock_host_class.return_value.__enter__.return_value = mock_build_host

    # Mock the target host (Remote object)
    mock_target = MagicMock(spec=Remote)
    mock_target.target = "user@host"
    mock_target.host_connection.return_value.__enter__.return_value = mock_build_host

    # Mock run methods
    mock_build_host.run.return_value = MagicMock(returncode=0, stderr="", stdout="")
    mock_build_host.become_root.return_value.__enter__.return_value = mock_build_host

    mock_machine = MagicMock(spec=Machine)
    mock_machine._class_ = "nixos"
    mock_machine.name = "test-machine"
    mock_machine.flake = MagicMock()
    mock_machine.flake.nix_options = []
    mock_machine.select.side_effect = Exception()  # Simulate no mobile workaround

    with patch("clan_lib.machines.update.upload_sources") as mock_upload:
        mock_upload.return_value = "/nix/store/test-path"

        with (
            patch("clan_lib.machines.update.generate_facts"),
            patch("clan_lib.machines.update.generate_vars"),
            patch("clan_lib.machines.update.upload_secrets"),
            patch("clan_lib.machines.update.upload_secret_vars"),
        ):
            # Call with safe_mode=False
            run_machine_update(
                machine=mock_machine,
                target_host=mock_target,
                build_host=None,
                upload_inputs=False,
                safe_mode=False,
            )

    # Verify the calls - check the build_host run calls
    calls = mock_build_host.run.call_args_list

    # Should have call with 'switch' command
    switch_call_found = False
    test_call_found = False

    for call in calls:
        args = call[0][0] if call[0] else []
        if "nixos-rebuild" in args and "switch" in args:
            switch_call_found = True
        if "nixos-rebuild" in args and "test" in args:
            test_call_found = True

    assert switch_call_found, "nixos-rebuild switch should be called in unsafe mode"
    assert not test_call_found, "nixos-rebuild test should NOT be called in unsafe mode"
