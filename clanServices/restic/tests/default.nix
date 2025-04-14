{ clanLib, restic-module, ... }:

# clanLib.testClan {}

# TODO use clanLib.testClan
(import ../../../checks/lib/test-inventory.nix) (
  { lib, ... }:
  {
    name = "data-mesher";

    clan = {
      inventory = {

        # Define machines
        machines.client-machine = { };
        machines.server-machine = { };
        modules.restic = restic-module;

        instances.test-restic = {

          module.name = "restic";

          roles.server.machines.server-machine = {
            # Server settings
            settings.directory = "/var/lib/restic";
          };


          roles.client.machines.client-machine = {
            # Client settings
          };


        };

      };
      directory = ./.;
    };

    # defaults = { };
    #
    # nodes = { };

    testScript = ''
      start_all()
      server.wait_for_unit("restic")
    '';
  }
)
