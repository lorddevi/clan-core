(import ../lib/container-test.nix) (
  { self, ... }:
  {
    name = "morph";

    nodes.machine =
      {  pkgs, ... }:
      {
        imports = [
          self.nixosModules.clanCore
          {
            clan.core.settings.machine.name = "machine";
            clan.core.settings.directory = ./.;
            environment.systemPackages = [ self.packages.${pkgs.system}.clan-cli ];

          }
        ];
      };
    testScript = ''
      start_all()
      machine.succeed("env CLAN_DIR=${self} clan machines enter morph-template --i-will-be-fired-for-using-this")
    '';
  }
)
