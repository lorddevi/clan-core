import importlib
import json
import logging
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from clan_cli.facts import public_modules as facts_public_modules
from clan_cli.facts import secret_modules as facts_secret_modules
from clan_cli.ssh.host_key import HostKeyCheck
from clan_cli.vars._types import StoreBase

from clan_lib.api import API
from clan_lib.errors import ClanError
from clan_lib.flake import Flake
from clan_lib.nix import nix_config, nix_test_store
from clan_lib.nix_models.clan import (
    InventoryMachine,
    InventoryMachineDeploy,
)
from clan_lib.nix_models.inventory import (
    MachineDeployTargethostType,
    MachineDescriptionType,
    MachineIconType,
    MachineNameType,
    MachineTagsType,
)
from clan_lib.persist.inventory_store import InventorySnapshot, InventoryStore
from clan_lib.ssh.remote import Remote

log = logging.getLogger(__name__)

if TYPE_CHECKING:
    from clan_cli.vars.generate import Generator


@dataclass(frozen=True)
class Machine:
    name: str
    flake: Flake
    machineClass: Literal["nixos", "darwin"]  # noqa: N815

    # We save the deploy information for get_machine to use
    _deploy: InventoryMachineDeploy = field(
        default_factory=lambda: InventoryMachineDeploy()
    )

    # UI information
    description: str | None = None
    icon: str | None = None
    tags: list[str] = field(default_factory=list)

    @classmethod
    def from_inv(
        cls, name: str, flake: Flake, *, inv: InventorySnapshot | None
    ) -> "Machine":
        return get_partial_machine(name=name, flake=flake, inv=inv)

    def get_machine(
        self,
        override_target_host: Remote | None = None,
        override_build_host: Remote | None = None,
    ) -> "FullMachine":
        """
        Load the full machine from the inventory.
        """
        return get_full_machine(self)

    def get_system(self) -> str:
        """
        Get the system of the machine.
        """
        return get_system(self)

    def to_inventory(self) -> InventoryMachine:
        """
        Convert the machine to a dictionary representation.
        """

        data = InventoryMachine(
            {
                "name": MachineNameType(self.name),
                "machineClass": self.machineClass,
                "deploy": {},
            }
        )

        if self.description:
            data["description"] = MachineDescriptionType(self.description)
        if self.icon:
            data["icon"] = MachineIconType(self.icon)
        if self.tags:
            data["tags"] = MachineTagsType(self.tags)

        return data

    @property
    def flake_dir(self) -> Path:
        return self.flake.path

    # Logging methods
    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.debug(msg, *args, **kwargs)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.info(msg, *args, **kwargs)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.error(msg, *args, **kwargs)

    # Nix methods
    def nix(
        self,
        attr: str,
        nix_options: list[str] | None = None,
    ) -> Any:
        """
        Build the machine and return the path to the result
        accepts a secret store and a facts store # TODO
        """
        if nix_options is None:
            nix_options = []

        config = nix_config()
        system = config["system"]

        return self.flake.select(
            f'clanInternals.machines."{system}".{self.name}.{attr}',
            nix_options=nix_options,
        )

    def eval_nix(
        self,
        attr: str,
        extra_config: None | dict = None,
        nix_options: list[str] | None = None,
    ) -> Any:
        """
        eval a nix attribute of the machine
        @attr: the attribute to get
        """

        if extra_config:
            log.warning("extra_config in eval_nix is no longer supported")

        if nix_options is None:
            nix_options = []

        return self.nix(attr, nix_options)

    def build_nix(
        self,
        attr: str,
        extra_config: None | dict = None,
        nix_options: list[str] | None = None,
    ) -> Path:
        """
        build a nix attribute of the machine
        @attr: the attribute to get
        """

        if extra_config:
            log.warning("extra_config in build_nix is no longer supported")

        if nix_options is None:
            nix_options = []

        output = self.nix(attr, nix_options)
        output = Path(output)
        if tmp_store := nix_test_store():
            output = tmp_store.joinpath(*output.parts[1:])
        assert output.exists(), f"The output {output} doesn't exist"
        if isinstance(output, Path):
            return output
        msg = "build_nix returned not a Path"
        raise ClanError(msg)

    # TODO: We should remove the deployment.json and put it into the inventory
    @property
    def deployment(self) -> dict:
        deployment = json.loads(
            self.build_nix("config.system.clan.deployment.file").read_text()
        )
        return deployment

    @property
    def secrets_upload_directory(self) -> str:
        return self.deployment["facts"]["secretUploadDirectory"]

    @cached_property
    def secret_facts_store(self) -> facts_secret_modules.SecretStoreBase:
        module = importlib.import_module(self.deployment["facts"]["secretModule"])
        return module.SecretStore(machine=self)

    @cached_property
    def public_facts_store(self) -> facts_public_modules.FactStoreBase:
        module = importlib.import_module(self.deployment["facts"]["publicModule"])
        return module.FactStore(machine=self)

    @cached_property
    def secret_vars_store(self) -> StoreBase:
        module = importlib.import_module(self.deployment["vars"]["secretModule"])
        return module.SecretStore(machine=self)

    @cached_property
    def public_vars_store(self) -> StoreBase:
        module = importlib.import_module(self.deployment["vars"]["publicModule"])
        return module.FactStore(machine=self)

    @property
    def facts_data(self) -> dict[str, dict[str, Any]]:
        if self.deployment["facts"]["services"]:
            return self.deployment["facts"]["services"]
        return {}

    def vars_generators(self) -> list["Generator"]:
        from clan_cli.vars.generate import Generator

        clan_vars = self.deployment.get("vars")
        if clan_vars is None:
            return []
        generators: dict[str, Any] = clan_vars.get("generators")
        if generators is None:
            return []
        _generators = [Generator.from_json(gen) for gen in generators.values()]
        for gen in _generators:
            gen.machine(self)

        return _generators


@dataclass(frozen=True)
class MachineDeployClass:
    targetHost: Remote | None = None  # noqa: N815
    buildHost: Remote | None = None  # noqa: N815


@dataclass(frozen=True)
class FullMachine(Machine):
    system: str | None = None
    deploy: MachineDeployClass = field(default_factory=MachineDeployClass)

    def to_inventory(self) -> InventoryMachine:
        """
        Convert the machine to a dictionary representation.
        """

        data = InventoryMachine(
            {
                "name": MachineNameType(self.name),
                "machineClass": self.machineClass,
                "deploy": {},
            }
        )

        if self.deploy.targetHost:
            data["deploy"]["targetHost"] = MachineDeployTargethostType(
                self.deploy.targetHost.target
            )
        if self.deploy.buildHost:
            data["deploy"]["buildHost"] = MachineDeployTargethostType(
                self.deploy.buildHost.target
            )
        if self.description:
            data["description"] = MachineDescriptionType(self.description)
        if self.icon:
            data["icon"] = MachineIconType(self.icon)
        if self.tags:
            data["tags"] = MachineTagsType(self.tags)

        return data

    @classmethod
    def from_inv(
        cls,
        name: str,
        flake: Flake,
        *,
        inv: InventorySnapshot | None,
        override_target_host: Remote | None = None,
        override_build_host: Remote | None = None,
    ) -> "FullMachine":
        pmachine = get_partial_machine(
            name=name,
            flake=flake,
            inv=inv,
        )
        return get_full_machine(
            pmachine,
            override_build_host=override_build_host,
            override_target_host=override_target_host,
        )

    def to_partial(self) -> Machine:
        """
        Convert the machine to a PartialMachine.
        """
        return Machine(
            name=self.name,
            flake=self.flake,
            machineClass=self.machineClass,
            description=self.description,
            icon=self.icon,
            tags=self.tags,
        )

    def get_target_host(self) -> Remote:
        if self.deploy.targetHost is None:
            msg = f"'targetHost' is not set for machine '{self.name}'"
            raise ClanError(
                msg,
                description="See https://docs.clan.lol/guides/getting-started/deploy/#setting-the-target-host for more information.",
            )
        return self.deploy.targetHost

    def get_build_host(self) -> Remote:
        if self.deploy.buildHost is None:
            msg = f"'buildHost' is not set for machine '{self.name}'"
            raise ClanError(
                msg,
                description="See https://docs.clan.lol/guides/getting-started/deploy/#setting-the-build-host for more information.",
            )
        return self.deploy.buildHost


@API.register
def get_system(machine: Machine) -> str:
    try:
        system = machine.flake.select(
            f"{machine.machineClass}Configurations.{machine.name}.pkgs.hostPlatform.system"
        )
    except ClanError:
        log.warning(
            f"Machine '{machine.name}' has 'hostPlatform.system' not set, falling back to current system"
        )
        system = nix_config()["system"]

    return system


@API.register
def get_full_machine(
    pmachine: Machine,
    override_target_host: Remote | None = None,
    override_build_host: Remote | None = None,
) -> FullMachine:
    """
    Create a Machine instance by evaluating the machine config.
    """

    target_host_str = pmachine._deploy.get("targetHost")  # noqa: SLF001
    build_host_str = pmachine._deploy.get("buildHost")  # noqa: SLF001

    if target_host_str is None or build_host_str is None:
        networking = pmachine.eval_nix(
            "config.clan.core.networking.{?targetHost,?buildHost}"
        )
        target_host_str = networking.get("targetHost", target_host_str)
        build_host_str = networking.get("buildHost", build_host_str)

    target_host = override_target_host if override_target_host else None
    if target_host_str and target_host is None:
        target_host = Remote.from_deployment_address(
            machine_name=pmachine.name,
            address=target_host_str,
            host_key_check=HostKeyCheck.TOFU,
        )

    build_host = override_build_host if override_build_host else None
    if build_host_str and build_host is None:
        build_host = Remote.from_deployment_address(
            machine_name=pmachine.name,
            address=build_host_str,
            host_key_check=HostKeyCheck.TOFU,
        )

    machine_class = pmachine.machineClass
    if machine_class is None:
        msg = f"Machine '{pmachine.name}' does not have a machineClass"
        raise ClanError(msg)

    return FullMachine(
        name=pmachine.name,
        flake=pmachine.flake,
        machineClass=machine_class,
        deploy=MachineDeployClass(
            targetHost=target_host,
            buildHost=build_host,
        ),
        description=pmachine.description,
        icon=pmachine.icon,
        tags=pmachine.tags,
    )


@API.register
def get_partial_machine(
    name: str, flake: Flake, inv: InventorySnapshot | None
) -> Machine:
    """
    Create a Machine instance from the inventory without evaluating machine config.
    """

    if inv is None:
        inventory_store = InventoryStore(flake=flake)
        inv = inventory_store.read()

    machine = inv.get("machines", {}).get(name)
    if machine is None:
        machines = inv.get("machines", {}).keys()
        msg = f"Machine '{name}' not found. Available machines: {', '.join(machines)}"
        raise ClanError(msg)

    machine_class = machine.get("machineClass")
    if machine_class is None:
        msg = f"Machine '{name}' does not have a machineClass"
        raise ClanError(msg)

    deploy = machine.get("deploy", {})

    return Machine(
        name=name,
        flake=flake,
        _deploy=deploy,
        machineClass=machine_class,
        description=machine.get("description"),
        icon=machine.get("icon"),
        tags=machine.get("tags", []),
    )
