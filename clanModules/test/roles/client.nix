{ config, lib, ... }:
{
  _class = "clan";
  # singleInstance = true;
  # assertions = {
  #   x = config.."instance1".foo.x.bar
  # };

  perInstance =
    {
      # machineName,
      instanceName,
      instanceConfig,
      roles,
      # pkgs,
      # getVar,
      ...
    }:
    {
      nixosConfiguration =
        { config, lib, ... }:
        {
          # clan.test = instanceConfig;

          # debugging example of perInstance
          debug = roles.client.machines;
          clan.core.vars.generators.foo = {
            name = config.users.users;
            dependencies = [ "${instanceName}-bar" ];
          };
        };
    };
  # The code above would produce the following machine configuration:
  # nix-repl> :p nixosConfigurations.test-machine.config.clan.test
  # {
  #   foo = {
  #     static = { bar = 1; };
  #     x = { bar = 1; };
  #     y = { bar = 2; };
  #   };
  # }

  # The interface for configuring the service (role default)
  # Any options introduced here will be available in the Docs + UI.
  # Any options not declared here are purely internal. And not shown anywhere. (No docs, no UI)
  interface =
    { lib, ... }:
    {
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

  # Global config
  perService =
    { instanceNames,machineName, instanceConfigs, ... }:
    {
      # Static nixosConfiguration per service
      nixosConfiguration =
        { lib, config, ... }:
        {
          options = {
            debug = lib.mkOption {
              type = lib.types.listOf lib.types.raw; # lib.types.str);
            };
          };
          config.users.users.root.openssh.authorizedKeys.keys = [
            instanceConfigs.publicKey
          ];

          # Applied once on all machine where the module is enabled.
          # config.clan.test = {
          #   foo.static.bar = 1;
          # };
        };

      # TODO:
      # Static vars for the service. That don't need to know anything from nixosConfigurations. (MachineName, Role, etc. is available here)
      # vars.generators = {
      #   zerotier-identity = { };
      # };
    };
}
