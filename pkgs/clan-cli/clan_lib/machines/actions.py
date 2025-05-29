from clan_lib.api import API
from clan_lib.errors import ClanError
from clan_lib.machines.machines import Machine
from clan_lib.persist.inventory_store import InventoryStore
from clan_lib.persist.util import set_value_by_path


@API.register
def update_machine_conf(machine: Machine) -> None:
    inventory_store = InventoryStore(flake=machine.flake)
    inventory = inventory_store.read()

    machine_inv = inventory.get("machines", {}).get(machine.name)
    if machine_inv is None:
        msg = f"Machine {machine.name} not found in inventory"
        raise ClanError(msg)

    set_value_by_path(
        inventory,
        f"machines.{machine.name}",
        machine.to_inventory(),
    )

    inventory_store.write(
        inventory,
        message=f"Updated machine {machine.name} configuration",
    )
