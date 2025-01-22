## WARNING: Do not add core logic here.
## This is only a wrapper such that buildClan can be called as a function.
## Add any logic to ./module.nix
{
  lib,
  nixpkgs,
  clan-core,
}:
{
  ## Inputs
  directory, # The directory containing the machines subdirectory # allows to include machine-specific modules i.e. machines.${name} = { ... }
  # A map from arch to pkgs, if specified this nixpkgs will be only imported once for each system.
  # This improves performance, but all nipxkgs.* options will be ignored.
  # deadnix: skip
  inventory ? { },
  flakeInputs ? null, # Pass flakes inputs to the buildClan function for autoloading clanModules
  ## Special inputs (not passed to the module system as config)
  specialArgs ? { }, # Extra arguments to pass to nixosSystem i.e. useful to make self available # A set containing clan meta: name :: string, icon :: string, description :: string
  ##
  ...
}@attrs:
let
  flakeInputsChecked =
    if flakeInputs == null then
      throw "Please add the argument 'flakeInputs = inputs;' to your buildClan function"
    else
      flakeInputs;
  eval = import ./eval.nix {
    inherit
      lib
      nixpkgs
      clan-core
      flakeInputs
      ;
    specialArgs = lib.mkMerge [
      specialArgs
      { flakeInputs = flakeInputsChecked; }
    ];
    self = directory;
  };
  rest = builtins.removeAttrs attrs [ "specialArgs" ];
in
eval {
  imports = [
    rest
    # implementation
    ./module.nix
    ./auto-imports.nix
  ];
}
