import logging
import re
from dataclasses import dataclass

from clan_cli.machines.hardware import HardwareConfig

from clan_lib.api import API
from clan_lib.api.disk import MachineDiskMatter
from clan_lib.api.modules import parse_frontmatter
from clan_lib.dirs import specific_machine_dir
from clan_lib.flake import Flake
from clan_lib.machines.machines import Machine
from clan_lib.persist.inventory_store import InventoryStore

log = logging.getLogger(__name__)


@dataclass
class Hardware:
    hw_config: HardwareConfig | None = None
    disk_schema: MachineDiskMatter | None = None


def extract_header(c: str) -> str:
    header_lines = []
    for line in c.splitlines():
        match = re.match(r"^\s*#(.*)", line)
        if match:
            header_lines.append(match.group(1).strip())
        else:
            break  # Stop once the header ends
    return "\n".join(header_lines)


@API.register
def list_machines(
    flake: Flake, whitelist: list[str] | None = None
) -> dict[str, Machine]:
    inventory_store = InventoryStore(flake=flake)
    inventory = inventory_store.read()
    res = {}

    for iname in inventory.get("machines", {}):
        # If whitelist is provided, skip machines not in the whitelist
        if whitelist is not None and iname not in whitelist and len(whitelist) > 0:
            log.debug(f"Skipping machine {iname} as it is not in the whitelist.")
            continue

        machine = Machine.from_inv(
            name=iname,
            flake=flake,
            inv=inventory,
        )
        res[machine.name] = machine

    return res


@API.register
def get_hardware(machine: Machine) -> Hardware:
    hw_config = HardwareConfig.detect_type(machine)

    machine_dir = specific_machine_dir(machine)
    disk_schema: MachineDiskMatter | None = None
    disk_path = machine_dir / "disko.nix"
    if disk_path.exists():
        with disk_path.open() as f:
            content = f.read()
            header = extract_header(content)
            data, _rest = parse_frontmatter(header)
            if data:
                disk_schema = data  # type: ignore

    return Hardware(
        hw_config=hw_config,
        disk_schema=disk_schema,
    )
