(import ../lib/test-base.nix) (
  {
    config,
    self,
    lib,
    ...
  }:
  let

    # inherit (config.clanInternals) inventory;
    inherit (self.lib.inventory) buildInventory;

    inherit (config)
      directory
      # machines
      # pkgsForSystem
      # specialArgs
      ;

    serviceConfigs = buildInventory {
      inventory = {
        machines = {
          peer1 = { };
          peer2 = { };
        };
        services = {
          data-mesher.default = {
            roles.default.machines = [
              "peer1"
              "peer2"
            ];
          };
        };
        # modules = {
          # clanModule = ./clanModule;
          # legacyModule = ./legacyModule;
        # };
      };
      directory = ./.;
    };

    # serviceConfigs = (
    #   buildInventory {
    #
    #     inherit directory;
    #     # inventory.machines = {
    #     #   peer1 = {};
    #     #   peer2 = {};
    #     # };
    #
    #     inventory.services.data-mesher.default = {
    #       roles.default.machines = [
    #         (lib.trace "peer1")
    #         "peer2"
    #       ];
    #     };
    #   }
    # );

    common =
      { self, pkgs, ... }:
      {
        imports = [
        # machineimports
        self.clanModules.data-mesher
        # self.nixosModules.clanCore
        # {
        #   clan.core.settings.directory = ./.;
        #   environment.systemPackages = [ pkgs.killall ];
        #   clan.core.facts.services.mumble.public."mumble-cert".path = "/etc/mumble-cert";
        # }
        ];
      };
  in
  {
    name = "data-mesher";

    # enableOCR = true;

    nodes.peer1 =
      { ... }:
      {
        # imports = lib.traceValSeq ([ common ] ++ (serviceConfigs.machines.peer1.machineImports or [ ]));
        imports =
          [ common ] ++ serviceConfigs.machines.peer1.machineImports) [ ];
        config = {
          # builtins.trace serviceConfigs.machines.peer1.machineImports;
        };
      };

    nodes.peer2 =
      { ... }:
      {
        imports = [ common ] ++ serviceConfigs.machines.peer2.machineImports;
        config = { };
      };

    # TODO
    testScript = ''
      start_all()
      # peer1.succeed("systemctl status data-mesher")
    '';
  }
)
