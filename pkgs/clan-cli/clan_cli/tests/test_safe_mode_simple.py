"""Simplified tests for safe mode deployment functionality."""

import argparse

import pytest
from clan_cli.machines.update import register_update_parser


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


def test_safe_mode_can_be_disabled() -> None:
    """Test that safe mode can be disabled."""
    parser = argparse.ArgumentParser()
    register_update_parser(parser)

    # Parse with --no-safe-mode flag
    args = parser.parse_args(["machine1", "--no-safe-mode"])

    # Safe mode should be disabled
    safe_mode = not args.no_safe_mode
    assert safe_mode is False


def test_safe_mode_help_text() -> None:
    """Test that the help text for safe mode is correct."""
    parser = argparse.ArgumentParser()
    register_update_parser(parser)

    # Get the action for the --no-safe-mode flag
    for action in parser._actions:
        if hasattr(action, "dest") and action.dest == "no_safe_mode":
            assert action.help is not None
            assert "Disable safe mode" in action.help
            assert "not recommended" in action.help
            break
    else:
        pytest.fail("--no-safe-mode flag not found")
