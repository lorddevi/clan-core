(import ../lib/test-base.nix) (
  { self, ... }:
  let

    inherit (self.lib.inventory) buildInventory;

    serviceConfigs = buildInventory {
      inventory = {
        machines = {
          peer1 = { };
          peer2 = { };
        };
        services = {
          auto-upgrade.default = {
            roles.default.machines = [
              "peer1"
              "peer2"
            ];
          };
        };
        modules = {
          auto-upgrade = self.clanModules.auto-upgrade;
        };
      };
      directory = ./.;
    };

    common =
      { self, pkgs, ... }:
      {
        imports = [
          self.nixosModules.clanCore
          {
            clan.core.settings.directory = ./.;
            environment.systemPackages = [ pkgs.killall ];
            clan.core.vars.settings.secretStore = "vm";

            clan.autoUpgrade.refScript = "TODO";
            clan.autoUpgrade.peers = [ ];

          }
        ];
      };
  in
  {
    name = "auto-upgrade";

    nodes.peer1 =
      { ... }:
      {
        imports = [ common ] ++ serviceConfigs.machines.peer1.machineImports;
        config = {
          clan.autoUpgrade.peers = [ "peer2" ];
        };
      };

    nodes.peer2 =
      { ... }:
      {
        imports = [ common ] ++ serviceConfigs.machines.peer2.machineImports;
        config = {
          clan.autoUpgrade.peers = [ "peer1" ];
        };
      };

    testScript = ''
      start_all()


      peer1.succeed("systemctl status git-daemon")


      peer1.wait_for_unit("git-daemon")
      peer2.wait_for_unit("git-daemon")

      peer1.wait_for_unit("auto-upgrade-sync")
      peer2.wait_for_unit("auto-upgrade-sync")

    '';
  }
)
