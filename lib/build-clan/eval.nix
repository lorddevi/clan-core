{
  lib,
  nixpkgs,
  clan-core,
  flakeInputs,
  specialArgs ? { },
  self,
}:
# Returns a function that takes self, which should point to the directory of the flake
module:
(lib.evalModules {
  specialArgs = {
    inherit
      self
      clan-core
      nixpkgs
      flakeInputs
      ;
  };
  modules = [
    ./interface.nix
    module
    { inherit specialArgs; }
  ];
}).config
