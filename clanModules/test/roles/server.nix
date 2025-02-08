{
  _class = "clan";

  module.zerotier = {
    perInstance =
      { instanceName, serviceConfig, roles, machine, ... }:
      {
        nixosModule = {
          config.debug."${instanceName}-server" = serviceConfig;
        };
      };
    perService = {
      nixosModule =
        { lib, ... }:
        {
          options.debug = lib.mkOption {
            type = lib.types.attrsOf lib.types.raw;
          };
          config.debug = {
            static = "default";
          };
          # This is not cosmetic, it is strongly recommended for any shared options
          # Since they might be included via multiple roles
          # But the nixos module system deduplicates them
          imports = [ ../shared.nix ];
        };
    };
    # Shared interface
    interface =
      { lib, ... }:
      {
        options.foo = lib.mkOption {
          type = lib.types.str;
          default = "bar";
        };
      };
  };
}
