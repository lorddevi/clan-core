{ self, ... }:
{
  perSystem =
    { pkgs, ... }:
    {
      legacyPackages.converter = import ./convert.nix {
        inherit pkgs;
        clan-core = self;
      };
    };
}
