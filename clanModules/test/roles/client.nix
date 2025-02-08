{
  _class = "clan";


  module.zerotier = {
    perInstance =
      { instanceName, serviceConfig, roles, machine, ... }:
      {
        nixosModule = {
          config.debug."${instanceName}-client" = serviceConfig;
        };
      };
    perService = {
      nixosModule =
        { lib, ... }:
        {
          imports = [
            ../shared.nix
          ];
          options.debug = lib.mkOption {
            type = lib.types.attrsOf lib.types.raw;
          };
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
