import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.request import urlopen

from clan_lib.network import Network, NetworkTechnologyBase, Peer
from clan_lib.network.tor.lib import (
    is_tor_running,
    spawn_tor,
    ssh_tor_reachable,
    tor_online_test,
)
from clan_lib.ssh.remote import Remote, check_machine_ssh_reachable

log = logging.getLogger(__name__)


# @dataclass(frozen=True)
class NetworkTechnology(NetworkTechnologyBase):
    socks_port: int = 9050
    socks_address: str = "localhost"

    def is_running(self) -> bool:
        """Check if Tor is running by sending HTTP request to SOCKS port."""
        return is_tor_running(
            socks_address=self.socks_address, socks_port=self.socks_port
        )

    def ping(self, peer: Peer) -> None | float:
        if self.is_running():
            try:
                remote = Remote(
                    address=peer.host,
                    command_prefix=peer.name,
                    # socks_port=self.socks_port, # TODO add this to the remote class
                )

                # Use the existing SSH reachability check
                now = time.time()
                result = check_machine_ssh_reachable(remote)

                if result.ok:
                    return (time.time() - now) * 1000
                return None

            except Exception as e:
                log.debug(f"Error checking peer {peer.host}: {e}")
                return None
        return None

    @contextmanager
    def connection(self, network: Network) -> Iterator[Network]:
        if self.is_running():
            yield network
        else:
            # TODO start tor here and return a network with an instance of the NetworkTechnology where we override self.socks_port
            raise NotImplementedError

    def remote(self, peer: Peer) -> Remote:
        return Remote(
            address=peer.host,
            command_prefix=peer.name,
            # socks_port=self.socks_port, # TODO add this to the Remote class
        )
