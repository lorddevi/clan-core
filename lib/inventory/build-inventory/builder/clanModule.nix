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
  serviceConfigs = inventory.services.${serviceName};
  moduleType =
    roleName:
    lib.types.submoduleWith {
      modules = [
        ./authorOptions.nix
        (
          { config, ... }:
          {
            options.instances = lib.mkOption {
              default = lib.mapAttrs (_instanceName: _instanceConfig: {
              }) serviceConfigs;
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
                          serviceConfig = lib.mkOption {
                            default = { };
                            type = lib.types.submoduleWith {
                              modules = [
                                config.interface
                                serviceConfigs.${instanceName}.config or { }
                                (serviceConfigs.${instanceName}.roles.${roleName}.config or { })
                                (serviceConfigs.${instanceName}.machines.${machineName}.config or { })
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
                  instanceConfig = v.serviceConfig;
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
    };
in
({
  options.clanModule = lib.mkOption {
    default = lib.listToAttrs (
      lib.map (roleName: {
        name = roleName;
        value = {
          imports = config.roleImports;
        };
      }) config.matchedRoles
    );
    type = lib.types.attrsOf (
      lib.types.submoduleWith ({
        class = "clan";
        modules = [
          (
            { name, config, ... }:
            {
              options.debug = lib.mkOption {
                default = config;
              };
              options.module = lib.mkOption {
                type = lib.types.attrsOf (moduleType name);
                default = { };
              };
            }
          )
        ];
      })
    );
  };
})
