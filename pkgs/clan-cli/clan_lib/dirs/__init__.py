import logging
import os
import sys
import urllib.parse
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from clan_lib.errors import ClanError

if TYPE_CHECKING:
    from clan_lib.flake import Flake

log = logging.getLogger(__name__)


class MachineSpecProtocol(Protocol):
    @property
    def flake(self) -> "Flake": ...

    @property
    def name(self) -> str: ...


def get_clan_flake_toplevel_or_env() -> Path | None:
    if clan_dir := os.environ.get("CLAN_DIR"):
        return Path(clan_dir)
    return get_clan_flake_toplevel()


def get_clan_flake_toplevel() -> Path | None:
    return find_toplevel([".clan-flake", ".git", ".hg", ".svn", "flake.nix"])


def find_git_repo_root() -> Path | None:
    return find_toplevel([".git"])


def clan_key_safe(flake_url: str) -> str:
    """
    only embed the url in the path, not the clan name, as it would involve eval.
    """
    quoted_url = urllib.parse.quote_plus(flake_url)
    return f"{quoted_url}"


def find_toplevel(top_level_files: list[str]) -> Path | None:
    """Returns the path to the toplevel of the clan flake"""
    for project_file in top_level_files:
        initial_path = Path.cwd()
        path = Path(initial_path)
        while path.parent != path:
            if (path / project_file).exists():
                return path
            path = path.parent
    return None


class TemplateType(Enum):
    CLAN = "clan"
    DISK = "disk"
    MACHINE = "machine"


def clan_templates(template_type: TemplateType | None = None) -> Path:
    template_path = module_root().parent.parent.parent / "templates"

    if template_type is not None:
        template_path /= template_type.value

    if template_path.exists():
        return template_path

    template_path = module_root() / "clan_core_templates"

    if template_type is not None:
        template_path /= template_type.value

    if not template_path.exists():
        msg = f"BUG! clan core not found at {template_path}. This is an issue with packaging the cli"
        raise ClanError(msg)

    return template_path


def user_config_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.getenv("APPDATA", Path("~\\AppData\\Roaming\\").expanduser()))
    xdg_config = os.getenv("XDG_CONFIG_HOME")
    if xdg_config:
        return Path(xdg_config)
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/").expanduser()
    return Path("~/.config").expanduser()


def user_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(
            Path(os.getenv("LOCALAPPDATA", Path("~\\AppData\\Local\\").expanduser()))
        )
    xdg_data = os.getenv("XDG_DATA_HOME")
    if xdg_data:
        return Path(xdg_data)
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/").expanduser()
    return Path("~/.local/share").expanduser()


def user_cache_dir() -> Path:
    if sys.platform == "win32":
        return Path(
            Path(os.getenv("LOCALAPPDATA", Path("~\\AppData\\Local\\").expanduser()))
        )
    xdg_cache = os.getenv("XDG_CACHE_HOME")
    if xdg_cache:
        return Path(xdg_cache)
    if sys.platform == "darwin":
        return Path("~/Library/Caches/").expanduser()
    return Path("~/.cache").expanduser()


def user_gcroot_dir() -> Path:
    p = user_config_dir() / "clan" / "gcroots"
    p.mkdir(parents=True, exist_ok=True)
    return p


def machine_gcroot(flake_url: str) -> Path:
    # Always build icon so that we can symlink it to the gcroot
    gcroot_dir = user_gcroot_dir()
    clan_gcroot = gcroot_dir / clan_key_safe(flake_url)
    clan_gcroot.mkdir(parents=True, exist_ok=True)
    return clan_gcroot


def user_history_file() -> Path:
    return user_config_dir() / "clan" / "history"


def vm_state_dir(flake_url: str, vm_name: str) -> Path:
    clan_key = clan_key_safe(str(flake_url))
    return user_data_dir() / "clan" / "vmstate" / clan_key / vm_name


def machines_dir(flake: "Flake") -> Path:
    if flake.is_local:
        return get_clan_dir(flake) / "machines"

    store_path = flake.store_path
    assert store_path is not None, "Invalid flake object. Doesn't have a store path"
    return Path(store_path) / "machines"


def specific_machine_dir(machine: "MachineSpecProtocol") -> Path:
    return machines_dir(machine.flake) / machine.name


def module_root() -> Path:
    return Path(__file__).parent.parent


def nixpkgs_flake() -> Path:
    return (module_root() / "nixpkgs").resolve()


def nixpkgs_source() -> Path:
    return (module_root() / "nixpkgs" / "path").resolve()


def select_source() -> Path:
    return (module_root() / "select").resolve()

def get_clan_dir(flake: "Flake") -> Path:
    """
    Get the effective clan directory, respecting the clan.directory configuration.

    This is a convenience function that wraps get_clan_directories() to provide
    a simple way to get the clan directory path.

    Args:
        flake: The clan flake

    Returns:
        Path to the effective clan directory
    """
    from clan_lib.api.directory import get_clan_directories

    _, computed_dir = get_clan_directories(flake)
    return flake.path / computed_dir if computed_dir else flake.path

def get_vars_dir(flake: "Flake") -> Path:
    """
    Get the vars directory, respecting clan.directory configuration.

    Args:
        flake: The clan flake

    Returns:
        Path to the vars directory
    """
    return get_clan_dir(flake) / "vars"

def get_sops_dir(flake: "Flake") -> Path:
    """
    Get the sops directory, respecting clan.directory configuration.

    Args:
        flake: The clan flake

    Returns:
        Path to the sops directory
    """
    return get_clan_dir(flake) / "sops"

def get_vars_machine_dir(flake: "Flake", machine: str) -> Path:
    """
    Get the vars directory for a specific machine.

    Args:
        flake: The clan flake
        machine: Name of the machine

    Returns:
        Path to the machine's vars directory
    """
    return get_vars_dir(flake) / "per-machine" / machine

def get_vars_generator_dir(flake: "Flake", machine: str | None, generator_name: str, var_name: str, shared: bool = False) -> Path:
    """
    Get the vars directory for a specific generator and variable.

    Args:
        flake: The clan flake
        machine: Machine name (required if not shared)
        generator_name: Name of the generator
        var_name: Name of the variable
        shared: Whether this is a shared variable

    Returns:
        Path to the generator's variable directory
    """
    if shared:
        return get_vars_dir(flake) / "shared" / generator_name / var_name

    if machine is None:
        msg = "Machine name is required for non-shared variables"
        raise ValueError(msg)
    return get_vars_machine_dir(flake, machine) / generator_name / var_name
