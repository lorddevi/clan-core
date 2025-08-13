#!/usr/bin/env python3
"""Test script to verify clan machine update flags."""

import argparse
import sys
from pathlib import Path

# Add the clan-cli package to the path
sys.path.insert(0, str(Path(__file__).parent / "pkgs" / "clan-cli"))

from clan_cli.machines.update import register_update_parser

# Create a parser and register the update command
parser = argparse.ArgumentParser(
    prog="clan machine update", description="Test parser for update command"
)
register_update_parser(parser)

# Print the help
parser.print_help()

# Test parsing some example commands
print("\n" + "=" * 60)
print("Testing flag parsing:")
print("=" * 60)

test_cases = [
    ["machine1"],
    ["machine1", "--no-safe-mode"],
    ["machine1", "--rollback-timer", "10"],
    ["machine1", "--no-safe-mode", "--rollback-timer", "15"],
]

for test_args in test_cases:
    try:
        args = parser.parse_args(test_args)
        print(f"\nCommand: clan machine update {' '.join(test_args)}")
        print(f"  safe_mode: {not args.no_safe_mode}")
        print(f"  rollback_timer: {args.rollback_timer} minutes")
    except SystemExit:
        pass
