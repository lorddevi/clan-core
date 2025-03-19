(import ../lib/test-base.nix) (
  { config, self, ... }:
  let

    # inherit (config.clanInternals) inventory;
    inherit (self.lib.inventory) buildInventory;

    inherit (config)
      directory
      # machines
      # pkgsForSystem
      # specialArgs
      ;

    serviceConfigs = (
      buildInventory {
        inherit directory;

        inventory.services.data-mesher.default = {
          roles.default.machines = [
            "peer1"
            "peer2"
          ];
        };

      }
    );

    common =
      { self, pkgs, ... }:
      {
        # imports = [
        # machineimports
        # self.clanModules.mumble
        # self.nixosModules.clanCore
        # {
        #   clan.core.settings.directory = ./.;
        #   environment.systemPackages = [ pkgs.killall ];
        #   clan.core.facts.services.mumble.public."mumble-cert".path = "/etc/mumble-cert";
        # }
        # ];
      };
  in
  {
    name = "data-mesher";

    # enableOCR = true;

    nodes.peer1 =
      { ... }:
      {
        imports = [ common ] ++ (serviceConfigs.machines.peer1.machineImports or [ ]);
        config = {
          # builtins.trace serviceConfigs.machines.peer1.machineImports;
        };
      };

    nodes.peer2 =
      { ... }:
      {
        imports = [ common ] ++ (serviceConfigs.machines.peer2.machineImports or [ ]);
        config = { };
      };

    # TODO
    testScript = ''
      start_all()
      # peer1.succeed("systemctl status data-mesher")
    '';
  }
)
