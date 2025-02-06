{
  self,
  ...
}:
{
  clan.machines.cached-future-machine = {
    imports = [ "${self}/templates/clan/machineTemplates/machines/morph-template/configuration.nix" ];
    nixpkgs.hostPlatform = "x86_64-linux";
  };

  perSystem =
    {
      pkgs,
      ...
    }:
    {
      checks = pkgs.lib.mkIf (pkgs.stdenv.isLinux && pkgs.stdenv.hostPlatform.system != "aarch64-linux") {
        test-morph = (import ../lib/test-base.nix) {
          name = "morph";

          nodes =
            let
              shared =
                { ... }:
                {

                  imports = [
                    self.nixosModules.clanCore
                    {
                      clan.core.settings.machine.name = "machine";
                      clan.core.settings.directory = ./.;
                      environment.systemPackages = [ self.packages.${pkgs.system}.clan-cli ];
                      system.includeBuildDependencies = true;
                      system.switch.enable = true;
                    }
                  ];

                };
            in
            {
              base =
                { nodes, ... }:
                {
                  imports = [ shared ];
                };

              actual =
                { pkgs, nodes, ... }:
                let
                  dependencies = [
                    self
                    pkgs.nixos-anywhere
                    pkgs.stdenv.drvPath
                    pkgs.stdenvNoCC
                    nodes.base.config.system.build.toplevel
                    nodes.base.config.system.clan.deployment.file
                  ] ++ builtins.map (i: i.outPath) (builtins.attrValues self.inputs);
                  closureInfo = pkgs.closureInfo { rootPaths = dependencies; };
                in

                {
                  imports = [ shared ];
                  environment.etc."install-closure".source = "${closureInfo}/store-paths";
                  system.extraDependencies = dependencies;
                };
            };
          testScript = ''
            start_all()
            actual.succeed("env CLAN_DIR=${self} clan machines morph morph-template --i-will-be-fired-for-using-this --debug")
          '';
        } { inherit pkgs self; };
      };

    };
}
