from logging import getLogger
from typing import TYPE_CHECKING, cast

from clan_lib.flake.flake import Flake
from clan_lib.machines.actions import list_machines
from clan_lib.machines.delete import delete_machine
from clan_lib.machines.machines import Machine
from clan_lib.persist.inventory_store import InventoryStore

from . import API

if TYPE_CHECKING:
    from clan_lib.nix_models.clan import Inventory, Unknown

logger = getLogger(__name__)


@API.register
def set_clan_demo(flake: Flake) -> None:
    """Resets the demo state of the given Flake instance.
    This function is intended for use in demonstration scenarios
    where the Flake's state needs to be reverted to its initial configuration.
    """
    machines = list_machines(flake)
    for machine in machines:
        logger.info(f"Deleting machine: {machine}")
        delete_machine(Machine(flake=flake, name=machine))

    inventory_store = InventoryStore(flake)

    demo_state: Inventory = {
        "meta": {"name": "W", "description": "W's democlan"},
        "instances": {
            "admin": {
                "roles": {
                    "default": {
                        "settings": cast(
                            "Unknown",
                            {
                                "allowedKeys": {
                                    "wendell": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHuBIhNEnpDa9aTteV+RpxvUUrfE7rEYDnQzsNGW7VTJ root@Wendell",
                                    "hsjobeki": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGLuev3+8kF+pd1YnCRR7Kw9i9DswOMvGhvdQq6dEIJF johannes@hsjobeki"
                                }
                            },
                        ),
                        "tags": {"all": {}},
                    }
                }
            },
            "kde": {"roles": {"default": {"tags": {"all": {}}}}},
            "zerotier": {
                "roles": {
                    "controller": {"machines": {"wendell": {}}},
                    "peer": {"tags": {"all": {}}},
                }
            },
        },
        "machines": {
            "wendell": {
                "installedAt": 1700000000,
            }
        },
    }
    inventory_store._write(demo_state)  # noqa: SLF001
    logger.info("Demo state has been reset.")
