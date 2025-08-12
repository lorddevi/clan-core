"""Tests for post-installation connectivity verification."""

import argparse
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from clan_cli.machines.install import register_install_parser
from clan_lib.errors import ClanError
from clan_lib.machines.install import InstallOptions, run_machine_install


def test_connectivity_verification_cli_flags() -> None:
    """Test that connectivity verification CLI flags are properly parsed."""
    parser = argparse.ArgumentParser()
    register_install_parser(parser)

    # Test default behavior (verification enabled)
    args = parser.parse_args(["machine1"])
    assert hasattr(args, "skip_connectivity_check")
    assert args.skip_connectivity_check is False  # Verification is on by default

    # Test explicit disable
    args = parser.parse_args(["machine1", "--skip-connectivity-check"])
    assert args.skip_connectivity_check is True

    # Test custom timeout
    args = parser.parse_args(["machine1", "--connectivity-timeout", "600"])
    assert args.connectivity_timeout == 600


def test_install_options_defaults() -> None:
    """Test that InstallOptions has correct default values."""
    machine = MagicMock()
    opts = InstallOptions(machine=machine)

    assert opts.verify_connectivity is True  # Enabled by default
    assert opts.connectivity_timeout == 300  # 5 minutes default
    assert opts.connectivity_retry_interval == 5  # 5 seconds default


@patch("clan_lib.machines.install.check_machine_connectivity")
@patch("clan_lib.machines.install.run")
def test_installation_with_connectivity_verification(
    mock_run: Any, mock_verify: Any
) -> None:
    """Test that installation verifies connectivity when enabled."""
    # Setup mocks
    mock_run.return_value = MagicMock(returncode=0)
    mock_machine = MagicMock()
    mock_machine.name = "test-machine"
    mock_machine.debug = MagicMock()
    mock_machine.secret_facts_store.upload = MagicMock()
    mock_machine.secret_vars_store.populate_dir = MagicMock()
    mock_machine.flake = MagicMock()
    mock_machine.flake.precache = MagicMock()
    mock_machine.secrets_upload_directory = "/secrets"

    mock_target = MagicMock()
    mock_target.target = "user@host"
    mock_target.password = None
    mock_target.private_key = None
    mock_target.port = None
    mock_target.socks_port = None

    opts = InstallOptions(
        machine=mock_machine,
        verify_connectivity=True,
        connectivity_timeout=300,
    )

    with (
        patch("clan_lib.machines.install.generate_facts"),
        patch("clan_lib.machines.install.generate_vars"),
        patch("clan_lib.machines.install.TemporaryDirectory") as mock_temp_dir,
        patch("clan_lib.machines.install.Path"),
        patch("clan_lib.machines.install.nix_shell") as mock_nix_shell,
        patch(
            "clan_lib.machines.install.create_secret_key_nixos_anywhere"
        ) as mock_create_key,
    ):
        # Mock TemporaryDirectory context manager
        mock_temp_dir.return_value.__enter__.return_value = "/tmp/test-dir"
        mock_nix_shell.return_value = ["nixos-anywhere", "..."]
        mock_key = MagicMock()
        mock_key.private = "/tmp/test-key"
        mock_create_key.return_value = mock_key

        # Run installation
        run_machine_install(opts, mock_target)

    # Verify that connectivity check was called
    mock_verify.assert_called_once()
    call_args = mock_verify.call_args
    assert call_args[1]["remote"] == mock_target
    assert call_args[1]["timeout"] == 300
    assert call_args[1]["initial_delay"] == 10  # Wait for reboot


@patch("clan_lib.machines.install.check_machine_connectivity")
@patch("clan_lib.machines.install.run")
def test_installation_fails_on_connectivity_error(
    mock_run: Any, mock_verify: Any
) -> None:
    """Test that installation fails when connectivity verification fails."""
    # Setup mocks
    mock_run.return_value = MagicMock(returncode=0)
    mock_verify.side_effect = ClanError("Connection failed")

    mock_machine = MagicMock()
    mock_machine.name = "test-machine"
    mock_machine.debug = MagicMock()
    mock_machine.secret_facts_store.upload = MagicMock()
    mock_machine.secret_vars_store.populate_dir = MagicMock()
    mock_machine.flake = MagicMock()
    mock_machine.flake.precache = MagicMock()
    mock_machine.secrets_upload_directory = "/secrets"

    mock_target = MagicMock()
    mock_target.target = "user@host"
    mock_target.password = None
    mock_target.private_key = None
    mock_target.port = None
    mock_target.socks_port = None

    opts = InstallOptions(
        machine=mock_machine,
        verify_connectivity=True,
    )

    with (
        patch("clan_lib.machines.install.generate_facts"),
        patch("clan_lib.machines.install.generate_vars"),
        patch("clan_lib.machines.install.TemporaryDirectory") as mock_temp_dir,
        patch("clan_lib.machines.install.Path"),
        patch("clan_lib.machines.install.nix_shell") as mock_nix_shell,
        patch(
            "clan_lib.machines.install.create_secret_key_nixos_anywhere"
        ) as mock_create_key,
    ):
        # Mock TemporaryDirectory context manager
        mock_temp_dir.return_value.__enter__.return_value = "/tmp/test-dir"
        mock_nix_shell.return_value = ["nixos-anywhere", "..."]
        mock_key = MagicMock()
        mock_key.private = "/tmp/test-key"
        mock_create_key.return_value = mock_key

        # Installation should raise error when connectivity fails
        with pytest.raises(ClanError, match="Connection failed"):
            run_machine_install(opts, mock_target)


@patch("clan_lib.machines.install.check_machine_connectivity")
@patch("clan_lib.machines.install.run")
def test_installation_skips_verification_when_disabled(
    mock_run: Any, mock_verify: Any
) -> None:
    """Test that installation skips connectivity check when disabled."""
    # Setup mocks
    mock_run.return_value = MagicMock(returncode=0)
    mock_machine = MagicMock()
    mock_machine.name = "test-machine"
    mock_machine.debug = MagicMock()
    mock_machine.secret_facts_store.upload = MagicMock()
    mock_machine.secret_vars_store.populate_dir = MagicMock()
    mock_machine.flake = MagicMock()
    mock_machine.flake.precache = MagicMock()
    mock_machine.secrets_upload_directory = "/secrets"

    mock_target = MagicMock()
    mock_target.target = "user@host"
    mock_target.password = None
    mock_target.private_key = None
    mock_target.port = None
    mock_target.socks_port = None

    opts = InstallOptions(
        machine=mock_machine,
        verify_connectivity=False,  # Disabled
    )

    with (
        patch("clan_lib.machines.install.generate_facts"),
        patch("clan_lib.machines.install.generate_vars"),
        patch("clan_lib.machines.install.TemporaryDirectory") as mock_temp_dir,
        patch("clan_lib.machines.install.Path"),
        patch("clan_lib.machines.install.nix_shell") as mock_nix_shell,
        patch(
            "clan_lib.machines.install.create_secret_key_nixos_anywhere"
        ) as mock_create_key,
    ):
        # Mock TemporaryDirectory context manager
        mock_temp_dir.return_value.__enter__.return_value = "/tmp/test-dir"
        mock_nix_shell.return_value = ["nixos-anywhere", "..."]
        mock_key = MagicMock()
        mock_key.private = "/tmp/test-key"
        mock_create_key.return_value = mock_key

        # Run installation
        run_machine_install(opts, mock_target)

    # Verify that connectivity check was NOT called
    mock_verify.assert_not_called()
