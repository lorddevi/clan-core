SSH access over Tor hidden service, allowing secure remote access to your machine through the Tor network without exposing your IP address.

## Example Usage

```nix
inventory.instances = {
  tor-ssh = {
    module = {
      name = "tor-ssh";
      input = "clan";
    };
    roles.default.machines.myserver = {
      settings.sshPort = 22;
    };
  };
}
```

The service generates:
- `private`: The private key for the Tor hidden service
- `hostname`: The `.onion` hostname for accessing the service