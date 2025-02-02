# ClanModules breaking change announcement

Clan modules that use the inventory will need to be updated by hand.

The migration can be trivial but must be done by hand.

## What changed?

ClanModules are now custom clan modules. They are no longer just nixos modules that get included into a machine.
This is due to how we want to implement support for scaling multiple instances of services such as Networking, Backups, Monitoring, File Sharing, etc.

A ClanModule is now a like a producer of `nixosModules` instead of directly beeing one.

So a typical module now looks as follows:

```nix
# MyModule/roles/controller.nix
# This file contains all configuration values that end up on a client
{
  perInstance =  { instanceName, instanceConfig, roles, getVar, ... }:
    {
      # Stuff that needs to be configured for each instance of the service.
      nixosConfiguration =
        { config, lib, ... }:
        {
          clan.test = instanceConfig;

          # debugging example of perInstance
          debug.${instanceName} = instanceConfig;
        };

        # This file defines the controller (roles/controller.nix)
        # Example: We must allow all peers by their ip
        peers = roles."peer".machines;
        peerIps = builtins.map (
            machineName:
                # We know the instanceName based on the outer context
                (getVar {
                    inherit machineName;
                    name = "zerotier-ip";
                }).value
          ) config.peers;
        };

    };

  # The public inventory interface for configuring the service
  # via:
  # <>.config                         [prio low]
  # <>.roles.<roleName>.config         [prio medium]
  # <>.machines.<machineName>.config   [prio high]
  # The config is merged using the options from below by priority from low to high.
  #
  # Any options introduced here will be available in the Docs + UI.
  # Any options not declared here are purely internal. And not shown anywhere. (No docs, no UI)
  #
  # IMPORTANT: Since we declare the interface for configuring a distributed service
  # This interface cannot depend on any value that comes from a machine. (nixosConfig)
  # Defaults that depend on 'nixosConfig' can be set via lib.mkOptionDefault or lib.mkDefault via perService as shown.
  interface =
    { lib, ... }:
    {
      # { foo :: { ${name} :: { bar = Int; }; }; }
      options = {
        foo = lib.mkOption {
          type = lib.types.attrsOf (
            lib.types.submodule {
              options.bar = lib.mkOption {
                type = lib.types.int;
              };
            }
          );
        };
      };
    };

  #
  perService = {instanceNames, instanceConfigs,...}:{
    # nixosConfiguration for the service in general
    nixosConfiguration =
      { lib, config, ... }:
      {
        # Applied once on all machine where the module is enabled.
        config.clan.test = {
          foo.static.bar = 1;
        };

        # Example of a default that depends on the machine
        foo.bar.bar = lib.mkOptionDefault config.users.bla.name;

        # Include a debug option for perInstance.
        # This will not be shown in the UI / docs. See the comment on 'interface'.
        options = {
          debug = lib.mkOption {
            type = lib.types.attrsOf lib.types.raw;
          };
        };
      };

    # TODO:
    # Static vars for the service. That don't need to know anything from nixosConfigurations. (MachineName, Role, etc. is available here)
    vars.generators = {roles, instanceNames, instanceConfigs, ... }: {
      zerotier-identity = { };
    };
  };

  # Some services might not support multiple instances still
  # 'false' by default
  singleInstance = true;
}
```
