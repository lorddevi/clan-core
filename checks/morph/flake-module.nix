{
  self,
  lib,
  ...
}:
{
  clan.machines.test-morph-machine = {
    clan.core.networking.targetHost = "test-morph-machine";
    fileSystems."/".device = lib.mkDefault "/dev/vda";
    boot.loader.grub.device = lib.mkDefault "/dev/vda";

    imports = [ self.nixosModules.test-morph-machine ];
  };
  flake.nixosModules = {

    test-morph-machine =
      { lib, modulesPath, ... }:
      {
        imports = [
          (modulesPath + "/testing/test-instrumentation.nix") # we need these 2 modules always to be able to run the tests
          (modulesPath + "/profiles/qemu-guest.nix")
          ../lib/minify.nix
        ];

        environment.etc."install-successful".text = "ok";

        nixpkgs.hostPlatform = "x86_64-linux";
        boot.consoleLogLevel = lib.mkForce 100;
        boot.kernelParams = [ "boot.shell_on_fail" ];

        # disko config
        boot.loader.grub.efiSupport = lib.mkDefault true;
        boot.loader.grub.efiInstallAsRemovable = lib.mkDefault true;
        clan.core.vars.settings.secretStore = "vm";
      };
  };

  perSystem =
    {
      pkgs,
      lib,
      ...
    }:
    {
      checks = pkgs.lib.mkIf (pkgs.stdenv.isLinux && pkgs.stdenv.hostPlatform.system != "aarch64-linux") {
        test-installation = (import ../lib/test-base.nix) {
          name = "morph";

          nodes.machine =
            let

              dependencies = [
                self
                pkgs.nixos-anywhere
                pkgs.stdenv.drvPath
                pkgs.stdenvNoCC
                self.nixosConfigurations.test-morph-machine.config.system.build.diskoScript
                self.nixosConfigurations.test-morph-machine.config.system.build.toplevel
                self.nixosConfigurations.test-morph-machine.config.system.clan.deployment.file
              ] ++ builtins.map (i: i.outPath) (builtins.attrValues self.inputs);
              closureInfo = pkgs.closureInfo { rootPaths = dependencies; };
            in

            { pkgs, ... }:
            {
              imports = [
                self.nixosModules.clanCore
                {
                  clan.core.settings.machine.name = "machine";
                  clan.core.settings.directory = ./.;
                  environment.systemPackages = [ self.packages.${pkgs.system}.clan-cli ];
                  environment.etc."install-closure".source = "${closureInfo}/store-paths";
                  system.extraDependencies = dependencies;

                }
              ];
            };
          testScript = ''
            start_all()
            machine.succeed("env CLAN_DIR=${self} clan machines enter morph-template --i-will-be-fired-for-using-this")
          '';
        };
      };

    };
}
