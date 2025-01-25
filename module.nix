let
  pkgs = import <nixpkgs> { };
  inherit (pkgs) lib;
  inherit (lib) mkOption types;

  eval = lib.evalModules {
    inherit modules;
  };

  # mkDeferredModuleType =
  #     module:
  #     types.deferredModuleWith {
  #       staticModules = [ module ];
  #     };
  # mkPerSystemType = mkDeferredModuleType;

  modules = [ module ];

  # apply = modules: system:
  #   (lib.evalModules {
  #     inherit modules;
  #     prefix = [ "perSystem" system ];
  #     specialArgs = {
  #       inherit system;
  #     };
  #     class = "perSystem";
  #   }).config;

  instanceNames = [ "foo" "bar"];
  module =
    { config, ... }:
    {
      options.perInstance =
        let
          modules = [
            {
              _module.args.instanceName = "one";
            }
          ];
        in
        lib.mkOption {
          type = (lib.types.deferredModuleWith {
            staticModules = modules;
          });
          # A function that returns a piece of a NixOS configuration for this machine.
          default = _: { };
        };
      options.result = lib.mkOption {
        type = lib.types.raw;
        # HOW to apply the evaluated modules to .config?
        default = (lib.evalModules { modules = [config.perInstance]; }).config;
      };
      options.nixos = lib.mkOption {
        type = lib.types.submoduleWith { modules = [ config.perInstance ]; };
        default = { };
      };
      config = {
        perInstance =
          { instanceName, ... }:
          {
            options.a = mkOption {
              type = types.str;
            };
            config.a = instanceName;
            # piece of config
          };
      };
    };
in
{
  inherit eval;
}
