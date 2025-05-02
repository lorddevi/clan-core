import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from clan_cli.dirs import user_cache_dir, user_data_dir
from vm_spawner.data import ArgMachine, Config
from vm_spawner.kvm.deploy_vm import VMConfig, delete_vm, deploy_vm_auto
from vm_spawner.ssh import generate_ssh_key


class VmSpawner:
    config: Config
    vm: VMConfig | None = None

    def __init__(self) -> None:
        self.config = Config(
            debug=logging.getLogger().getEffectiveLevel() <= logging.DEBUG,
            data_dir=user_data_dir() / "vm_spawner",
            cache_dir=user_cache_dir(),
            tr_dir=user_data_dir() / "vm_spawner" / "terraform",
            clan_dir=user_data_dir() / "vm_spawner" / "clan",
            ssh_keys=[generate_ssh_key(user_data_dir() / "vm_spawner")],
        )

    def create(self, machines: list[ArgMachine]) -> None:
        if self.config is None:
            msg = "Config not set"
            raise ValueError(msg)
        self.vm = deploy_vm_auto("kvm@clan.lol")

    def list(self) -> list[VMConfig]:
        return [self.vm] if self.vm else []

    def destroy(self) -> None:
        if self.config is None:
            msg = "Config not set"
            raise ValueError(msg)
        assert self.vm is not None
        delete_vm("kvm@clan.lol", self.vm.name)
        self.vm = None


@pytest.fixture
def vms(temporary_home: Path) -> Iterator[VmSpawner]:
    vms = VmSpawner()
    try:
        yield vms
    finally:
        vms.destroy()
