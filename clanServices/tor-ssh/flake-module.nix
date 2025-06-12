{ lib, self, ... }:
{
  clan.modules = {
    tor-ssh = lib.modules.importApply ./default.nix { };
  };

  perSystem =
    { pkgs, ... }:
    {
      checks = lib.optionalAttrs (pkgs.stdenv.isLinux) {
        tor-ssh-service = import ./tests/vm/default.nix {
          inherit pkgs;
          clan-core = self;
          nixosLib = import (self.inputs.nixpkgs + "/nixos/lib") { };
        };
      };
    };
}
