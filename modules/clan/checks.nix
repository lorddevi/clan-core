{ lib, nixpkgs, ... }:
{
  checks.minNixpkgsVersion = {
    assertion = lib.hasPrefix "25.05" nixpkgs.lib.version;
    message = ''
      Nixpkgs version: ${nixpkgs.lib.version} is incompatible with the 25.05 version of clan-core.
      ---
      You should change the version of `clan-core` to match your `nixpkgs`.
      Please read: https://docs.clan.lol/guides/nixpkgs-flake-input

      You can ignore this check by setting:
      clan.checks.minNixpkgsVersion.ignore = true;
      ---
    '';
  };
}
