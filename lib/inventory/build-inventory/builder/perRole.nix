{
  config,
  lib,
  inventory,
  serviceName,
  machineName,
  resolvedRolesPerInstance,
  matchedRoles,
  ...
}:
let
  instanceConfigs = inventory.services.${serviceName};

  modulesForRole = roleName: [
    ./authorOptions.nix
    (
      { config, ... }:
      {
        options.instances = lib.mkOption {
          default = lib.mapAttrs (_instanceName: _instanceConfig: {
          }) instanceConfigs;
          type = lib.types.attrsOf (
            lib.types.submoduleWith {
              modules = [
                (
                  { name, ... }:
                  let
                    instanceName = name;
                  in
                  {
                    options = {
                      instanceConfig = lib.mkOption {
                        default = { };
                        type = lib.types.submoduleWith {
                          modules = [
                            config.interface
                            instanceConfigs.${instanceName}.config or { }
                            (instanceConfigs.${instanceName}.roles.${roleName}.config or { })
                            (instanceConfigs.${instanceName}.machines.${machineName}.config or { })
                          ];
                        };
                      };
                    };
                  }
                )
              ];
            }
          );
        };
        options.machineImports = lib.mkOption {
          type = lib.types.listOf lib.types.deferredModule;
          default = [ { } ];
        };
        options.outputsPerInstance = lib.mkOption {
          type = lib.types.attrsOf (
            lib.types.submoduleWith {
              modules = [
                {
                  options.nixosModule = lib.mkOption {
                    default = { };
                    type = lib.types.deferredModule;
                  };
                }
              ];
            }
          );
          default = builtins.mapAttrs (instanceName: v: ({
            _module.args = {
              inherit
                instanceName
                ;
              instanceConfig = v.instanceConfig;
              machine = {
                name = machineName;
                roles = matchedRoles;
              };
              roles = resolvedRolesPerInstance.${instanceName};
            };
            # The deferred module
            # This is defined by the module author
            imports = [ config.perInstance ];
          })) config.instances;
        };
        config.machineImports =
          # Static imports
          [
            config.perRole.nixosModule
          ]
          # Per instance imports
          ++ (builtins.attrValues (builtins.mapAttrs (_i: v: v.nixosModule) config.outputsPerInstance));
      }
    )
  ];
  moduleType =
    roleName:
    lib.types.submoduleWith {
      modules = modulesForRole roleName;
    };
in
({
  options.perRole = lib.mkOption {
    default = {};
    type = lib.types.deferredModuleWith {
      staticModules = [
        ({ roleName, ...}: {
          _file = ./perRole.nix;
          imports = config.roleImports;
          options.module = lib.mkOption {
            type = lib.types.lazyAttrsOf (moduleType roleName);
          };
        })
      ];
    };
    apply = module: roleName: (lib.evalModules {
        modules = [ module ];
        prefix = [ ];
        specialArgs = {
          inherit roleName;
        };
        class = "clan.service";
    }).config;
  };
  options.allRoles = lib.mkOption {
    type = lib.types.lazyAttrsOf lib.types.unspecified;
    internal = true;
    default = lib.genAttrs matchedRoles config.perRole;
  };
})
