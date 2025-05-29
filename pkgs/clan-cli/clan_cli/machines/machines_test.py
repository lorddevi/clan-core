import pytest
from clan_lib.flake import Flake
from clan_lib.machines.machines import Machine
from clan_lib.persist.inventory_store import InventoryStore

# Functions to test
from clan_cli.tests.fixtures_flakes import FlakeForTest


@pytest.mark.parametrize(
    "test_flake_with_core",
    [
        # Two nixos machines
        {
            "inventory_expr": r"""{
                machines.jon1 = { };
                machines.jon2 = { machineClass = "nixos"; };
                machines.sara = { machineClass = "darwin"; };
            }"""
        },
    ],
    # Important!
    # tells pytest to pass these values to the fixture
    # So we can write it to the flake fixtures
    indirect=True,
)
@pytest.mark.with_core
def test_inventory_machine_detect_class(
    test_flake_with_core: FlakeForTest,
) -> None:
    """
    Testing different inventory deserializations
    Inventory should always be deserializable to a dict
    """
    flake = Flake(str(test_flake_with_core.path))
    inventory_store = InventoryStore(flake=flake)
    inventory = inventory_store.read()

    machine_jon1 = Machine.from_inv(name="jon1", flake=flake, inv=inventory)
    machine_jon2 = Machine.from_inv(name="jon2", flake=flake, inv=inventory)
    machine_sara = Machine.from_inv(name="sara", flake=flake, inv=inventory)
    assert machine_jon1.machineClass == "nixos"
    assert machine_jon2.machineClass == "nixos"
    assert machine_sara.machineClass == "darwin"
