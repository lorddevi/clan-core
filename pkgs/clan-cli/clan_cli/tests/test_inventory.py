from clan_cli.inventory.classes import Inventory, Machine, Meta


def test_make_meta_minimal() -> None:
    # Name is required
    res = Meta(
        {
            "name": "foo",
        }
    )

    assert res == {"name": "foo"}


def test_make_inventory_minimal() -> None:
    # Meta is required
    res = Inventory(
        {
            "meta": Meta(
                {
                    "name": "foo",
                }
            ),
        }
    )

    assert res == {"meta": {"name": "foo"}}


def test_make_machine_minimal() -> None:
    # Empty is valid
    res = Machine({})

    assert res == {}
