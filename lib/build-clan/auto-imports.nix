{
  lib,
  flakeInputs,
  ...
}:

let
  # Returns an attrset with inputs that have the attribute `clanModules`
  inputsWithClanModules = lib.filterAttrs (
    _name: value: builtins.hasAttr "clanModules" value
  ) flakeInputs;
  inputsWithClanModulesWithFile = lib.mapAttrs (
    name: value:
    value
    // {
      clanModules = lib.mapAttrs (_modName: modValue: {
        input = name;
        src = modValue;
      }) value.clanModules;
    }
  ) inputsWithClanModules;

  flattenedClanModules = lib.foldl' (
    acc: input:
    lib.mkMerge [
      acc
      input.clanModules
    ]
  ) { } (lib.attrValues inputsWithClanModulesWithFile);
in
{
  clanInternals.remoteModules = inputsWithClanModulesWithFile;
  inventory.clanModules = flattenedClanModules;
}
