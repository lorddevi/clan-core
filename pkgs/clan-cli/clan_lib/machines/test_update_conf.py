import logging
from pathlib import Path

import pytest
from clan_cli.tests.fixtures_flakes import ClanFlake

from clan_lib.flake import Flake
from clan_lib.machines.actions import update_machine_conf
from clan_lib.machines.machines import (
    FullMachine,
)
from clan_lib.ssh.remote import HostKeyCheck, Remote

log = logging.getLogger(__name__)


@pytest.mark.with_core
def test_update_machine_conf(temporary_home: Path, flake: ClanFlake) -> None:
    # We set build and target host in nix
    config = flake.machines["my_machine"]
    config["nixpkgs"]["hostPlatform"] = "x86_64-linux"
    config["clan"]["core"]["networking"]["targetHost"] = "root@example.com"
    config["clan"]["core"]["networking"]["buildHost"] = "root@example.com"
    flake.refresh()

    # we override the build host in the machine object
    machine = FullMachine.from_inv(
        "my_machine",
        Flake(str(flake.path)),
        inv=None,
        override_build_host=Remote.from_deployment_address(
            machine_name="my_machine",
            address="user@build.example.com",
            host_key_check=HostKeyCheck.NONE,
        ),
    )

    # we check that the target host is loaded correctly from nix and source is "nix"
    assert machine.deploy.targetHost is not None
    assert machine.deploy.targetHost.data is not None
    assert machine.deploy.targetHost.data.address == "example.com"
    assert machine.deploy.targetHost.data.user == "root"
    assert machine.deploy.targetHost.source == "nix"

    # we check that the build host is loaded correctly from the override and source is "override"
    assert machine.deploy.buildHost is not None
    assert machine.deploy.buildHost.data is not None
    assert machine.deploy.buildHost.data.address == "build.example.com"
    assert machine.deploy.buildHost.data.user == "user"
    assert machine.deploy.buildHost.source == "override"

    # we update the inventory with the overridden build host
    update_machine_conf(machine)

    # we reload the full machine
    machine = FullMachine.from_inv("my_machine", Flake(str(flake.path)), inv=None)

    # we check that the build host is now set through the inventory
    # as the inventory should have precedence over the nix config
    assert machine.deploy.buildHost is not None
    assert machine.deploy.buildHost.data is not None
    assert machine.deploy.buildHost.data.user == "user"
    assert machine.deploy.buildHost.data.address == "build.example.com"
    assert machine.deploy.buildHost.source == "inventory"
