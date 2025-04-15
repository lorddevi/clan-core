{ clanLib, restic-module, ... }:

# clanLib.testClan {}

# TODO use clanLib.testClan
(import ../../../checks/lib/test-inventory.nix) (
  { lib, ... }:
  {
    name = "restic";

    clan = {
      inventory = {

        # Define machines
        machines.client_machine = { };
        machines.server_machine = { };
        modules.restic = restic-module;

        instances.test-restic = {

          module.name = "restic";

          roles.server.machines.server_machine = {
            # Server settings
            settings.directory = "/var/lib/restic";
          };


          roles.client.machines.client_machine = {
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

      server_machine.wait_for_unit("restic-rest-server")
    '';
  }
)
