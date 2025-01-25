# Generate partial NixOS configurations for every machine in the inventory
# This function is responsible for generating the module configuration for every machine in the inventory.
{ lib, clan-core }:
let
  resolveTags =
    # Inventory, { machines :: [string], tags :: [string] }
    {
      serviceName,
      instanceName,
      roleName,
      inventory,
      members,
    }:
    {
      machines =
        members.machines or [ ]
        ++ (builtins.foldl' (
          acc: tag:
          let
            # For error printing
            availableTags = lib.foldlAttrs (
              acc: _: v:
              v.tags or [ ] ++ acc
            ) [ ] (inventory.machines);

            tagMembers = builtins.attrNames (
              lib.filterAttrs (_n: v: builtins.elem tag v.tags or [ ]) inventory.machines
            );
          in
          if tagMembers == [ ] then
            lib.warn ''
              inventory.services.${serviceName}.${instanceName}: - ${roleName} tags: no machine with tag '${tag}' found.
              Available tags: ${builtins.toJSON (lib.unique availableTags)}
            '' [ ]
          else
            acc ++ tagMembers
        ) [ ] members.tags or [ ]);
    };

  checkService =
    modulepath: serviceName:
    builtins.elem "inventory"
      (clan-core.lib.modules.getFrontmatter modulepath serviceName).features or [ ];

  extendMachine =
    { machineConfig, inventory }:
    [
      # (lib.optionalAttrs (machineConfig.deploy.targetHost or null != null) {
      #   config.clan.core.networking.targetHost = machineConfig.deploy.targetHost;
      # })
      # {
      #   assertions = lib.foldlAttrs (
      #     acc: serviceName: _serviceConfigs:
      #     acc
      #     ++ [
      #       {
      #         assertion = checkService inventory.modules.${serviceName} serviceName;
      #         message = ''
      #           Service ${serviceName} cannot be used in inventory. It does not declare the 'inventory' feature.

      #           To allow it add the following to the beginning of the README.md of the module:

      #             ---
      #             ...

      #             features = [ "inventory" ]
      #             ---

      #           Also make sure to test the module with the 'inventory' feature enabled.

      #         '';
      #       }
      #     ]
      #   ) [ ] inventory.services;
      # }
    ];

  compileMachineModules =
    # Returns a NixOS configuration for the machine 'machineName'.
    # Return Format: { imports = [ ... ]; config = { ... }; options = { ... } }
    {
      machineName,
      machineConfig,
      inventory,
      directory,
    }:
    lib.mapAttrs (
      # String, { ${instance_name} :: ServiceConfig }
      serviceName: serviceConfigs':
      let
        compiledModulesPerService = lib.evalModules {
          modules = [
            (
              { config, lib, ... }:
              let
                clanSubModuleType =
                  lib.types.submoduleWith {
                    modules = [
                      {
                        options = {
                          nixosConfiguration = lib.mkOption {
                            type = lib.types.deferredModule;
                          };
                        };
                      }
                    ];
                  };
              in
              {
                imports = [
                  (inventory.modules.${serviceName} + "/roles/default.nix")
                ];
                options.perInstance = lib.mkOption {
                  type = lib.types.deferredModule;
                };
                options.serviceConfigs = lib.mkOption {
                  type = lib.types.attrsOf (
                    lib.types.submoduleWith {
                      modules = [ config.interface ];
                    }
                  );
                  default = lib.mapAttrs (i: c: c.config) serviceConfigs';
                };

                options.modulesPerInstance = lib.mkOption {
                  # default = { ${instanceName} = config.perInstance {inherit instanceName instanceConfig; }; };
                  type = lib.types.attrsOf (
                    clanSubModuleType
                  );
                  default = builtins.mapAttrs (instanceName: instanceConfig: ({
                    _module.args = {
                      inherit instanceConfig instanceName;
                    };
                    imports = [ config.perInstance ];
                  })) config.serviceConfigs;
                };
                # One global import per service
                options.perService = lib.mkOption {
                  type = clanSubModuleType;
                  default = { };
                };
                options.interface = lib.mkOption {
                  type = lib.types.deferredModule;
                  default = { };
                };
                options.machineImports = lib.mkOption {
                  type = lib.types.listOf lib.types.deferredModule;
                  default =
                    (builtins.attrValues (builtins.mapAttrs (i: v: v.nixosConfiguration) config.modulesPerInstance))
                    ++ [
                      config.perService.nixosConfiguration
                      # Include the interface for the service
                      # As a deferred module
                      # Problem: config.interface is evaluated twice
                      # - to evaluate the instanceConfig
                      # - as part of the machine configuration
                      {
                        options = {
                          # Name of the service
                          clan.test = lib.mkOption {
                            default = {
                              foo = {
                                bar = 1;
                              };
                            };
                            type = lib.types.submoduleWith { modules = [ config.interface ]; };
                          };
                        };
                      }
                    ];
                  readOnly = true;
                };
              }
            )
          ];
        };
      in
      compiledModulesPerService
    ) inventory.services;
  # Global extension for each machine
  # ++ (extendMachine { inherit machineConfig inventory; });
  /*
    Returns a CompiledModule that itself contains NixOS modules targeted for the machine.

    {Inventory, directory} -> { ${machineName} :: { ${serviceName} :: CompiledModule; }; }
    # CompiledModule is an evalModules result.
    # config.machineImports contains the imports for the machine.
  */
  buildInventory =
    { inventory, directory }:
    # For every machine in the inventory, build a NixOS configuration
    # For each machine generate config, forEach service, if the machine is used.
    builtins.mapAttrs (
      machineName: machineConfig:
      compileMachineModules {
        inherit
          machineName
          machineConfig
          inventory
          directory
          ;
      }
    ) (inventory.machines or { });
in
{
  inherit buildInventory;
}
