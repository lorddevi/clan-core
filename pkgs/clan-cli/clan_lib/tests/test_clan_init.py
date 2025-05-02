import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import clan_cli.clan.create
import pytest
from clan_cli.cmd import run
from clan_cli.dirs import nixpkgs_flake, specific_machine_dir
from clan_cli.errors import ClanError
from clan_cli.flake import Flake
from clan_cli.inventory import patch_inventory_with
from clan_cli.inventory.classes import Machine as InventoryMachine
from clan_cli.inventory.classes import MachineDeploy
from clan_cli.machines.create import CreateOptions as ClanCreateOptions
from clan_cli.machines.create import create_machine
from clan_cli.machines.hardware import HardwareConfig
from clan_cli.machines.install import InstallOptions, install_machine
from clan_cli.machines.list import ConnectionOptions, check_machine_online
from clan_cli.machines.machines import Machine
from clan_cli.nix import nix_command
from clan_cli.secrets.key import generate_key
from clan_cli.secrets.sops import maybe_get_admin_public_key
from clan_cli.secrets.users import add_user
from clan_cli.ssh.host import Host
from clan_cli.ssh.host_key import HostKeyCheck
from vm_spawner.data import ArgMachine, SSHKeyPair

from clan_lib.api.disk import hw_main_disk_options, set_machine_disk_schema
from clan_lib.tests.vms import VmSpawner

log = logging.getLogger(__name__)


# TODO: We should add something like this into clan_cli
# because nixos-anywhere can corrupt the terminal
def reset_terminal() -> None:
    """
    Reset the terminal to its initial state, similar to 'tput reset'.
    This clears the screen, resets all attributes, and moves cursor to home position.
    """
    run(
        nix_command(
            [
                "shell",
                "--inputs-from",
                f"{nixpkgs_flake()!s}",
                "nixpkgs#ncurses",
                "-c",
                "tput",
                "reset",
            ]
        )
    )


# TODO: We shouldn't need this wrapper, but the API is not coherent
def create_machine_wrap(
    clan_dir: Flake, user_name: str, machine_name: str, host_ip: str
) -> None:
    host = Host(user=user_name, host=host_ip)

    inv_machine = InventoryMachine(
        name=machine_name, deploy=MachineDeploy(targetHost=host.target)
    )

    create_machine(ClanCreateOptions(clan_dir, inv_machine, target_host=host.target))


def check_machine_online_wrap(
    clan_dir_flake: Flake, machine: Machine, private_key: Path
) -> None:
    for _ in range(60):
        result = check_machine_online(
            str(clan_dir_flake),
            machine.name,
            ConnectionOptions(keyfile=str(private_key), timeout=1),
        )
        if result == "Online":
            break

    assert result == "Online"


@dataclass
class InventoryWrapper:
    services: dict[str, Any]


@dataclass
class InvSSHKeyEntry:
    username: str
    ssh_pubkey_txt: str


def create_base_inventory(ssh_keys_pairs: list[SSHKeyPair]) -> InventoryWrapper:
    ssh_keys = [
        InvSSHKeyEntry("nixos-anywhere", ssh_keys_pairs[0].public.read_text()),
    ]
    for num, ssh_key in enumerate(ssh_keys_pairs[1:]):
        ssh_keys.append(InvSSHKeyEntry(f"user_{num}", ssh_key.public.read_text()))

    """Create the base inventory structure."""
    inventory: dict[str, Any] = {
        "sshd": {
            "someid": {
                "roles": {
                    "server": {
                        "tags": ["all"],
                        "config": {},
                    }
                }
            }
        },
        "state-version": {
            "someid": {
                "roles": {
                    "default": {
                        "tags": ["all"],
                    }
                }
            }
        },
        "admin": {
            "someid": {
                "roles": {
                    "default": {
                        "tags": ["all"],
                        "config": {
                            "allowedKeys": {
                                key.username: key.ssh_pubkey_txt for key in ssh_keys
                            },
                        },
                    },
                }
            }
        },
    }

    return InventoryWrapper(services=inventory)


def install_single_machine(
    clan_dir_flake: Flake, private_key: Path, machine: Machine, debug: bool
) -> None:
    # ===== CHECK MACHINE/s ONLINE ======
    check_machine_online_wrap(clan_dir_flake, machine, private_key)

    # ===== GET FACTER REPORT (via kexec phase) ======
    # TODO: Will nixos-anywhere ignore kexec if the machine is already a NixOS machine?
    host = machine.target_host
    log.info("Running kexec to get facter report")
    install_machine(
        InstallOptions(
            machine,
            target_host=host.target,
            update_hardware_config=HardwareConfig.NIXOS_FACTER,
            phases="kexec",
            identity_file=private_key,
            debug=debug,
        )
    )

    # ===== Create Disko Config ======
    facter_path = (
        specific_machine_dir(clan_dir_flake.path, machine.name) / "facter.json"
    )
    with facter_path.open("r") as f:
        facter_report = json.load(f)

    disk_devs = hw_main_disk_options(facter_report)

    assert disk_devs is not None

    placeholders = {"mainDisk": disk_devs[0]}
    set_machine_disk_schema(
        clan_dir_flake.path, machine.name, "single-disk", placeholders
    )

    # ===== INSTALL MACHINE/s ======
    # We need to set the user to root after the kexec phase
    # as this os image only has the root user
    host.user = "root"
    log.info("Installing machine")
    install_machine(
        InstallOptions(
            machine,
            target_host=host.target,
            update_hardware_config=HardwareConfig.NIXOS_FACTER,
            phases="disko,install,reboot",
            identity_file=private_key,
            debug=debug,
        )
    )


@pytest.mark.impure_vm
def test_clan_init_api(vms: VmSpawner) -> None:
    clan_dir = vms.config.clan_dir

    # ===== CREATE CLAN ======
    # TODO: We need to generate a lock file for the templates
    clan_cli.clan.create.create_clan(
        clan_cli.clan.create.CreateOptions(template_name="minimal", dest=clan_dir)
    )
    assert clan_dir.is_dir()
    assert (clan_dir / "flake.nix").is_file()

    # ===== CREATE SOPS KEY ======
    sops_key = maybe_get_admin_public_key()
    if sops_key is None:
        # TODO: In the UI we need a view for this
        sops_key = generate_key()
    else:
        msg = "SOPS key already exists, please remove it before running this test"
        raise ClanError(msg)

    # TODO: This needs to be exposed in the UI and we need a view for this
    add_user(
        clan_dir,
        name="testuser",
        keys=[sops_key],
        force=False,
    )

    # ===== CREATE VM ======
    vms.create(
        [
            ArgMachine(
                name="milo",
                arch="x86_64",
                os_image="ubuntu-24.04",
            )
        ]
    )
    tmachines = vms.list()
    assert len(tmachines) == 1

    # ===== CREATE MACHINE/s ======
    clan_dir_flake = Flake(str(clan_dir))
    machines: list[Machine] = []
    for tr_machine in tmachines:
        """Set up a single machine in the inventory."""
        host_ip = (
            f"[{tr_machine['ipv6']}]"
            if tr_machine["ipv6"] is not None
            else tr_machine["ipv4"]
        )
        assert host_ip is not None

        create_machine_wrap(
            clan_dir_flake,
            user_name="root",
            machine_name=tr_machine["name"],
            host_ip=host_ip,
        )

        machine = Machine(
            name=tr_machine["name"],
            flake=clan_dir_flake,
            host_key_check=HostKeyCheck.NONE,
            private_key=vms.config.ssh_keys[0].private,
        )
        machines.append(machine)
    assert len(machines) == 1
    assert machines[0].name == "milo"

    # Invalidate cache because of new machine creation
    clan_dir_flake.invalidate_cache()

    # ===== CREATE BASE INVENTORY ======
    inventory = create_base_inventory(vms.config.ssh_keys)
    patch_inventory_with(vms.config.clan_dir, "services", inventory.services)

    # Invalidate cache because of new inventory
    clan_dir_flake.invalidate_cache()

    # ===== INSTALL MACHINE ======
    install_single_machine(
        clan_dir_flake, vms.config.ssh_keys[0].private, machines[0], debug=True
    )
    reset_terminal()
    log.info("Clan configuration initialized")

    # Invalidate cache because of new facter report
    clan_dir_flake.invalidate_cache()

    check_machine_online_wrap(clan_dir_flake, machine, vms.config.ssh_keys[0].private)
