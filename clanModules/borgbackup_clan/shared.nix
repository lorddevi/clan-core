{ lib, ... }:
let
  inherit (lib) mkOption types;
in
{
  options.borgbackup = lib.mkOption {
    type = lib.types.submodule;
    default = { };
  };
}
