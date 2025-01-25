# clanModule
{
  perInstance =
    { instanceName, instanceConfig, ...}:
    {
      nixosConfiguration =
        { config, lib, ... }:
        {
          clan.test = instanceConfig;

          # debugging example of perInstance
          debug.${instanceName} = instanceConfig;
        };

      # Do we want the same for roles? => perRole
      # Should 'perRole' be nested in perInstance ?
      # perRole = {roleName, roleConfig, ... }: {};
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


  # The interface for configuring the service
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

  perService = {
    # Static nixosConfiguration per service
    nixosConfiguration =
      { lib, ... }:
      {
        # Include a debug option for perInstance.
        # This will not be shown in the UI / docs. See the comment on 'interface'.
        options = {
          debug = lib.mkOption {
            type = lib.types.attrsOf lib.types.raw;
          };
        };

        # Applied once on all machine where the module is enabled.
        config.clan.test = {
          foo.static.bar = 1;
        };
      };

    # TODO:
    # Static vars for the service. That don't need to know anything from nixosConfigurations. (MachineName, Role, etc. is available here)
    # vars = { ... };
  };
}
