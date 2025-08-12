"""Simplified tests for post-installation connectivity verification."""

import argparse
from unittest.mock import MagicMock

import pytest
from clan_cli.machines.install import register_install_parser
from clan_lib.machines.install import InstallOptions


def test_connectivity_verification_is_default() -> None:
    """Test that connectivity verification is enabled by default."""
    parser = argparse.ArgumentParser()
    register_install_parser(parser)

    # Parse without any connectivity check flags
    args = parser.parse_args(["machine1"])

    # Verification should be on by default (skip_connectivity_check=False)
    assert hasattr(args, "skip_connectivity_check")
    assert args.skip_connectivity_check is False


def test_connectivity_verification_can_be_disabled() -> None:
    """Test that connectivity verification can be disabled."""
    parser = argparse.ArgumentParser()
    register_install_parser(parser)

    # Parse with --skip-connectivity-check flag
    args = parser.parse_args(["machine1", "--skip-connectivity-check"])
    assert args.skip_connectivity_check is True


def test_connectivity_timeout_can_be_customized() -> None:
    """Test that connectivity timeout can be customized."""
    parser = argparse.ArgumentParser()
    register_install_parser(parser)

    # Parse with custom timeout
    args = parser.parse_args(["machine1", "--connectivity-timeout", "600"])
    assert args.connectivity_timeout == 600


def test_install_options_defaults() -> None:
    """Test that InstallOptions has correct default values."""
    machine = MagicMock()
    opts = InstallOptions(machine=machine)

    assert opts.verify_connectivity is True  # Enabled by default
    assert opts.connectivity_timeout == 300  # 5 minutes default
    assert opts.connectivity_retry_interval == 5  # 5 seconds default


def test_install_help_text() -> None:
    """Test that the help text for install verification is correct."""
    parser = argparse.ArgumentParser()
    register_install_parser(parser)

    # Get the action for the --skip-connectivity-check flag
    for action in parser._actions:
        if hasattr(action, "dest") and action.dest == "skip_connectivity_check":
            assert action.help is not None
            assert "skip post-installation" in action.help.lower()
            assert "connectivity verification" in action.help.lower()
            break
    else:
        pytest.fail("--skip-connectivity-check flag not found")
