# Wraps all services in one fixed point module
{ lib, config, specialArgs, _ctx, ... }:
let
  inherit (lib) mkOption types;
  inherit (types) attrsWith submoduleWith;
in
{
  options =  {
    mappedServices = mkOption {
      visible = false;
      type = attrsWith {
        placeholder = "mappedServiceName";
        elemType = submoduleWith {
          modules = [
            ({ name, ... }: {
              _module.args._ctx = [ name ];
              _module.args._globals = config._globals;
              # _module.args.clanLib = specialArgs.clanLib;
            })
            ./service-module.nix
            #  feature modules
            (lib.modules.importApply ./api-feature.nix { inherit (specialArgs) clanLib; prefix = _ctx; })
          ];
        };
      };
      default = throw "No services defined";
    };
    _globals = mkOption {
      type = submoduleWith {
        modules = [
          {
            options.vars.generators = mkOption {
              type = types.attrsOf types.raw;
              default = { };
            };
          }
        ] ++ lib.mapAttrsToList (_: service: service._globals) config.mappedServices;
      };
      default = { };
    };
    debug = mkOption {
      default = lib.mapAttrsToList (_: service: service._globals) config.mappedServices;
    };
  };
}
