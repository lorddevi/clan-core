from collections.abc import Callable
from pathlib import Path

import pytest
from clan_cli.tests.fixtures_flakes import FlakeForTest

from clan_lib.dirs import (
    clan_key_safe,
    get_clan_directories,
    machines_dir,
    vm_state_dir,
)
from clan_lib.errors import ClanError
from clan_lib.flake import Flake


@pytest.mark.with_core
def test_get_clan_directories_default(test_flake_with_core: FlakeForTest) -> None:
    flake = Flake(str(test_flake_with_core.path))
    source_dir, computed_dir = get_clan_directories(flake)

    assert source_dir.startswith("/nix/store/")
    assert "source" in source_dir

    computed_path = Path(computed_dir)

    assert computed_path == Path()


@pytest.mark.with_core
def test_get_clan_directories_invalid_flake() -> None:
    invalid_flake = Flake("/non/existent/path")

    with pytest.raises(ClanError):
        get_clan_directories(invalid_flake)


@pytest.mark.with_core
def test_get_clan_directories_with_direct_directory_config(
    clan_flake: Callable[..., Flake],
) -> None:
    """Test get_clan_directories with clan.directory set directly in Nix configuration"""
    flake = clan_flake(
        raw="""
{
  directory = ./direct-config;
}
""",
    )

    test_subdir = Path(flake.path) / "direct-config"
    test_subdir.mkdir(exist_ok=True)

    source_dir, computed_dir = get_clan_directories(flake)

    assert source_dir.startswith("/nix/store/")
    assert "source" in source_dir

    assert computed_dir == "direct-config"


def test_clan_key_safe() -> None:
    assert clan_key_safe("/foo/bar") == "%2Ffoo%2Fbar"


def test_vm_state_dir_identity() -> None:
    dir1 = vm_state_dir("https://some.clan", "vm1")
    dir2 = vm_state_dir("https://some.clan", "vm1")
    assert str(dir1) == str(dir2)


def test_vm_state_dir_no_collision() -> None:
    dir1 = vm_state_dir("/foo/bar", "vm1")
    dir2 = vm_state_dir("https://some.clan", "vm1")
    assert str(dir1) != str(dir2)


@pytest.mark.with_core
def test_machines_dir_default(test_flake_with_core: FlakeForTest) -> None:
    """Test machines_dir returns correct path with default configuration"""
    flake = Flake(str(test_flake_with_core.path))
    machines_path = machines_dir(flake)

    # Should be flake.path/machines
    assert machines_path == flake.path / "machines"


@pytest.mark.with_core
def test_machines_dir_custom_directory(
    clan_flake: Callable[..., Flake],
) -> None:
    """Test machines_dir respects clan.directory configuration"""
    flake = clan_flake(
        raw="""
{
  directory = ./custom-config;
}
"""
    )

    custom_dir = Path(flake.path) / "custom-config"
    custom_dir.mkdir(exist_ok=True)

    machines_path = machines_dir(flake)

    # Should be custom-config/machines, not just machines
    assert machines_path == flake.path / "custom-config" / "machines"


@pytest.mark.with_core
def test_machines_dir_nested_directory(
    clan_flake: Callable[..., Flake],
) -> None:
    """Test machines_dir works with nested directory paths"""
    flake = clan_flake(
        raw="""
{
  directory = ./config/data;
}
"""
    )

    nested_dir = Path(flake.path) / "config" / "data"
    nested_dir.mkdir(parents=True, exist_ok=True)

    machines_path = machines_dir(flake)

    # Should be config/data/machines
    assert machines_path == flake.path / "config" / "data" / "machines"
