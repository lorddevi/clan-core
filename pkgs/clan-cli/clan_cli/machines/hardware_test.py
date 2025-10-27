from collections.abc import Callable
from pathlib import Path

import pytest
from clan_lib.errors import ClanError
from clan_lib.flake.flake import Flake
from clan_lib.machines.hardware import HardwareConfig
from clan_lib.machines.machines import Machine

from clan_cli.tests.helpers import cli


def test_create_command_no_flake(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ClanError):
        cli.run(["machines", "update-hardware-config", "machine"])


@pytest.mark.with_core
def test_hardware_config_path_default_directory(
    clan_flake: Callable[..., Flake],
) -> None:
    """Test that hardware config files are placed in machines/ by default"""
    flake = clan_flake(raw="{}")

    # Create machines directory
    machines_dir = flake.path / "machines"
    machines_dir.mkdir(exist_ok=True)

    machine = Machine(flake=flake, name="test-machine")
    backend = HardwareConfig.NIXOS_FACTER

    config_path = backend.config_path(machine)

    # Should be in machines/test-machine/facter.json
    expected_path = flake.path / "machines" / "test-machine" / "facter.json"
    assert config_path == expected_path


@pytest.mark.with_core
def test_hardware_config_path_custom_directory(
    clan_flake: Callable[..., Flake],
) -> None:
    """Test that hardware config files respect clan.directory configuration"""
    flake = clan_flake(
        raw="""
{
  directory = ./custom-config;
}
"""
    )

    # Create the custom directory
    custom_dir = flake.path / "custom-config"
    custom_dir.mkdir(exist_ok=True)

    machines_dir = custom_dir / "machines"
    machines_dir.mkdir(exist_ok=True)

    machine = Machine(flake=flake, name="test-machine")
    backend = HardwareConfig.NIXOS_FACTER

    config_path = backend.config_path(machine)

    # Should be in custom-config/machines/test-machine/facter.json
    expected_path = (
        flake.path / "custom-config" / "machines" / "test-machine" / "facter.json"
    )
    assert config_path == expected_path


@pytest.mark.with_core
def test_hardware_config_path_nested_directory(
    clan_flake: Callable[..., Flake],
) -> None:
    """Test that hardware config files work with nested directory paths"""
    flake = clan_flake(
        raw="""
{
  directory = ./config/clan-data;
}
"""
    )

    # Create the nested directory
    nested_dir = flake.path / "config" / "clan-data"
    nested_dir.mkdir(parents=True, exist_ok=True)

    machines_dir = nested_dir / "machines"
    machines_dir.mkdir(exist_ok=True)

    machine = Machine(flake=flake, name="test-machine")
    backend = HardwareConfig.NIXOS_GENERATE_CONFIG

    config_path = backend.config_path(machine)

    # Should be in config/clan-data/machines/test-machine/hardware-configuration.nix
    expected_path = (
        flake.path
        / "config"
        / "clan-data"
        / "machines"
        / "test-machine"
        / "hardware-configuration.nix"
    )
    assert config_path == expected_path
