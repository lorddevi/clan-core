{ lib, ... }:
{
  options.shared = lib.mkOption {
    type = lib.types.listOf lib.types.raw;
  };
  config.shared = [ "somefoo" ];
}
