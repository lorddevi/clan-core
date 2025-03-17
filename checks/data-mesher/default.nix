(import ../lib/test-base.nix) (
  { config, clan-core, ... }:
  let

    inherit (config.clanInternals) inventory;
    inherit (clan-core.lib.inventory) buildInventory;

    inherit (config)
      directory
      # machines
      # pkgsForSystem
      # specialArgs
      ;

    serviceConfigs = (
      buildInventory {
        inherit inventory directory;
      }
    );

    common =
      { self, pkgs, ... }:
      {
        # imports = [

        # machineimports

        # self.clanModules.mumble
        # {
        #   clan.services.mumble.user = "alice";
        # }
        # self.nixosModules.clanCore
        # (self.inputs.nixpkgs + "/nixos/tests/common/x11.nix")
        # {
        #   clan.core.settings.directory = ./.;
        #   environment.systemPackages = [ pkgs.killall ];
        #   clan.core.facts.services.mumble.secret."mumble-key".path = "/etc/mumble-key";
        #   clan.core.facts.services.mumble.public."mumble-cert".path = "/etc/mumble-cert";
        # }
        # ];

      };
  in
  {
    name = "data-mesher";

    enableOCR = true;

    nodes.peer1 =
      { ... }:
      {
        imports = [
          common
          (serviceConfigs.machines.peer1.machineImports or [ ])
        ];
      };

    nodes.peer2 =
      { ... }:
      {
        imports = [
          common
          (serviceConfigs.machines.peer2.machineImports or [ ])
        ];
      };

    # TODO
    testScript = ''
      start_all()
    '';
  }
)
