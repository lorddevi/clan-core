{ ... }:
let
  module = ./default.nix;
in
{
  clan.modules = {
    desktop = module;
  };
  perSystem = { ... }:
  {
    # Run as: nix build .#checks.x86_64-linux.desktop-environments
    clan.nixosTests.desktop-environments = {
      imports = [ ./tests/vm/default.nix ];

      clan.modules."@clan/desktop" = module;
    };
  };
}
