{
  ...
}:
let
  module = ./default.nix;
in
{
  clan.modules = {
    xonotic = module;
  };
}
