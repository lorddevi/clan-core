{ lib, clan-core, config, inventory, ... }:
    let
        inherit (lib) mkOption types;
        submodule = m: types.submoduleWith { modules = [ m ]; };

        checkService =
          modulepath: serviceName:
          builtins.elem "inventory"
            (clan-core.lib.modules.getFrontmatter modulepath serviceName).features or [ ];
    in
{
  options = {
    # TODO: add this to the toplevel
    compiledMachine = mkOption {
      type = types.raw;
    };
    perService = mkOption {
      default =  ./perService.nix;
      type = types.deferredModuleWith {
        staticModules = [
          {
            _file = ./perMachine.nix;
            options.machineName = lib.traceVal (mkOption {
              default = config.machineName;
              type = types.str;
            });
            options.serviceName = (mkOption {
              type = types.str;
            });
          }
        ];
      };
      apply = module: serviceName: (lib.evalModules {
          modules = [ module {
            _file = ./perMachine.nix;
            config.serviceName = serviceName;
          } ];
          prefix = [ "perMachine" config.machineName "perService" serviceName ];
          specialArgs = {
            inherit (config) inventory directory;
            inherit clan-core;
          };
      }).config;
    };
    allServices = mkOption {
      type = types.attrsOf (types.submoduleWith {
        modules = [
          ({name,...}:{
            _file = ./perService.nix;
            options.machineName = mkOption {
              type = types.str;
              default = config.machineName;
            };
            options.serviceName = mkOption {
              type = types.str;
              default = name;
            };
          })
        ];
      });
      default = lib.mapAttrs (name: serviceConfig: {
      }) inventory.services;
    };

    compiledServices = mkOption {
      # type = types.attrsOf;
      type = types.attrsOf (
        types.submoduleWith {
          modules = [
            (
              { name, ... }:
              let
                serviceName = name;
              in
              {
                options = {
                  machineName = mkOption {
                    default = config.machineName;
                    readOnly = true;
                  };
                  serviceName = mkOption {
                    default = serviceName;
                    readOnly = true;
                  };
                  # Outputs
                  machineImports = mkOption {
                    type = types.listOf types.raw;
                  };
                  supportedRoles = mkOption {
                    type = types.listOf types.str;
                  };
                  matchedRoles = mkOption {
                    type = types.listOf types.str;
                  };
                  isClanModule = mkOption {
                    type = types.bool;
                  };
                  machinesRoles = mkOption {
                    type = types.attrsOf (types.listOf types.str);
                  };
                  resolvedRolesPerInstance = mkOption {
                    type = types.attrsOf (
                      types.attrsOf (submodule {
                        options.machines = mkOption {
                          type = types.listOf types.str;
                        };
                      })
                    );
                  };
                  assertions = mkOption {
                    type = types.attrsOf types.raw;
                  };
                };
              }
            )
          ];
        }
      );
    };
    machineImports = mkOption {
      type = types.listOf types.raw;
    };
  };

  imports = [
    ({inventory, directory, config, ...}: let
      compiledServices = lib.mapAttrs (
        _: serviceConfigs:
        (
          { config, ... }:
          let
            serviceName = config.serviceName;

            getRoleFile = role: builtins.seq role inventory.modules.${serviceName} + "/roles/${role}.nix";

            roleImports = lib.mapAttrsToList (
              roleName: machines:
              if builtins.elem config.machineName machines then
                inventory.modules.${serviceName} + "/roles/${roleName}.nix"
              else
                { }
            ) config.machinesRoles;
          in
          {
            _module.args = {
              machineName = config.machineName;
              inherit
                inventory
                clan-core
                serviceName
                ;
              resolvedRolesPerInstance = config.resolvedRolesPerInstance;
              matchedRoles = config.matchedRoles;
            };
            imports = [
              ./roles.nix
              ./perRole.nix
              {
                options.roleImports = lib.mkOption {
                  default = roleImports;
                };
              }
            ];
            isClanModule =
                let
                    firstRole = import (getRoleFile (builtins.head config.supportedRoles));
                in
                  (clan-core.lib.getModuleClass firstRole) == "clan.service";

            # The actual result
            machineImports =
              if config.isClanModule then
                # Fold over all roles
                # Fold over all defined modules
                lib.foldlAttrs (
                  acc: _roleName: v:
                  acc
                  ++ (lib.foldlAttrs (
                    acc: _moduleName: v:
                    acc ++ v.machineImports
                  ) [ ] v.module)
                ) [ ] config.allRoles
              else
               (clan-core.lib.legacyResolveImports {
                  supportedRoles = config.supportedRoles;
                  resolvedRolesPerInstance = config.resolvedRolesPerInstance;
                  machineName = config.machineName;
                  inherit
                    inventory
                    directory
                    serviceConfigs
                    serviceName
                    getRoleFile
                    ;
                });
            # Assertions
            assertions = {
              "checkservice.${serviceName}" = {
                assertion = checkService inventory.modules.${serviceName} serviceName;
                message = ''
                  Service ${serviceName} cannot be used in inventory. It does not declare the 'inventory' feature.

                  To allow it add the following to the beginning of the README.md of the module:

                    ---
                    ...

                    features = [ "inventory" ]
                    ---

                  Also make sure to test the module with the 'inventory' feature enabled.

                '';
              };
            };
          }
        )
      ) (inventory.services or { });

      # compiledMachine = compileMachine {
      #   inherit
      #     machineConfig
      #     ;
      # };

      machineImports = (
        # compiledMachine.machineImports
        [ ]
        ++ builtins.foldl' (
          acc: service:
          let
            failedAssertions = (lib.filterAttrs (_: v: !v.assertion) service.assertions);
            failedAssertionsImports =
              if failedAssertions != { } then
                [
                  {
                    clan.inventory.assertions = failedAssertions;
                  }
                ]
              else
                [
                  {
                    clan.inventory.assertions = {
                      "alive.assertion.inventory" = {
                        assertion = true;
                        message = ''
                          No failed assertions found for machine ${config.machineName}. This will never be displayed.
                          It is here for testing purposes.
                        '';
                      };
                    };
                  }
                ];
          in
          acc
          ++ service.machineImports
          # Import failed assertions
          ++ failedAssertionsImports
        ) [ ] (builtins.attrValues config.compiledServices)
      );
    in
    {
      inherit machineImports compiledServices;

      compiledMachine = {};
    })
  ];
}
