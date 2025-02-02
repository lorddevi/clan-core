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
      machineSettings,
      inventory,
      directory,
    }:
    lib.mapAttrs (
      # String, { ${instance_name} :: ServiceConfig }
      serviceName: serviceConfigs':
      let
        compiledModulesPerService = lib.evalModules {
          class = "clan";
          modules = [
            (
              { config, lib, ... }:
              let
                clanSubModuleType = lib.types.submoduleWith {
                  modules = [
                    {
                      options = {
                        nixosConfiguration = lib.mkOption {
                          type = lib.types.deferredModule;
                        };
                        # TODO: Add more options here
                        # - vars
                      };
                    }
                  ];
                };

                supportedRoles = clan-core.lib.modules.getRoles inventory.modules serviceName;
                resolvedRolesPerInstance = lib.mapAttrs (
                  instanceName: instanceConfig:
                  let
                    resolvedRoles = lib.genAttrs supportedRoles (
                      roleName:
                      resolveTags {
                        members = instanceConfig.roles.${roleName} or { };
                        inherit
                          instanceName
                          serviceName
                          roleName
                          inventory
                          ;
                      }
                    );
                    usedRoles = builtins.attrNames instanceConfig.roles;
                    unmatchedRoles = builtins.filter (role: !builtins.elem role supportedRoles) usedRoles;
                  in
                  if unmatchedRoles != [ ] then
                    throw ''
                      Service: '${serviceName}' Instance: '${instanceName}'
                      The following roles do not exist: ${builtins.toJSON unmatchedRoles}
                      Please use one of available roles: ${builtins.toJSON supportedRoles}
                    ''
                  else
                    resolvedRoles

                ) serviceConfigs';

                # Roles from all instances
                machineRoles = builtins.zipAttrsWith (
                  n: vs:
                  let
                    flat = builtins.foldl' (acc: s: acc ++ s.machines) [ ] vs;
                  in
                  lib.unique flat
                ) (builtins.attrValues resolvedRolesPerInstance);

                roleImports = lib.mapAttrsToList (
                  roleName: machines:
                  if builtins.elem machineName machines then
                    inventory.modules.${serviceName} + "/roles/${roleName}.nix"
                  else
                    { }
                ) machineRoles;

              in
              {
                options.resolvedRolesPerInstance = lib.mkOption {
                  default = resolvedRolesPerInstance;
                };
                options.debug = lib.mkOption {
                  default = config.modulesPerInstance.instance1;
                };
                options.assertions = lib.mkOption {
                  type = lib.types.attrsOf (
                    lib.types.submoduleWith {
                      modules = [
                        ({name,...}: {
                          id = name;
                          assertion = lib.types.bool;
                          message = lib.types.str;
                        })
                      ];
                    }
                  );
                  default = {
                    "inventory" = {
                      assertion = true;
                      message = "Inventory feature is enabled.";
                    };
                  };
                };
                options.behavior = lib.mkOption {
                  default = {
                    imports = roleImports;
                  };
                  type = lib.types.submoduleWith {
                    modules = [
                      {
                        options.perInstance = lib.mkOption {
                          type = lib.types.deferredModule;
                          # Empty
                          default = { nixosConfiguration = {}; };
                        };
                        # One global import per service
                        options.perService = lib.mkOption {
                          type = clanSubModuleType;
                          default = { nixosConfiguration = {}; };
                        };
                        options.interface = lib.mkOption {
                          type = lib.types.deferredModule;
                          default = { };
                        };
                      }
                    ];
                  };
                };
                # ServiceConfigs :: { ${instanceName} }
                options.serviceConfigs = lib.mkOption {
                  type = lib.types.attrsOf (
                    lib.types.submoduleWith {
                      modules = [
                        config.behavior.interface
                      ];
                    }
                  );
                  default = lib.mapAttrs (n: v: {
                    imports = [
                      v.config
                    ];
                  }) serviceConfigs';
                };
                options.commonArgs = lib.mkOption {
                  type = lib.types.attrsOf lib.types.raw;
                  default = {};
                };

                options.modulesPerInstance = lib.mkOption {
                  type = lib.types.attrsOf (clanSubModuleType);
                  default = builtins.mapAttrs (instanceName: instanceConfig: ({
                    _module.args = config.commonArgs // {
                      inherit
                        instanceConfig
                        instanceName
                        ;
                      roles = config.resolvedRolesPerInstance.${instanceName};
                      # Other special args
                    };
                    # The deferred module
                    # This is defined by the module author
                    imports = [ config.behavior.perInstance ];
                  })) config.serviceConfigs;
                };
                # Resulting imports
                options.machineImports = lib.mkOption {
                  type = lib.types.listOf lib.types.deferredModule;
                  default =
                    (builtins.attrValues (builtins.mapAttrs (i: v: v.nixosConfiguration) config.modulesPerInstance))
                    ++ [
                      config.behavior.perService.nixosConfiguration
                      # {
                      #   _file = "clan::buildInventory.perService";
                      #   imports = [  ];
                      # }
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
      machineName: machineSettings:
      compileMachineModules {
        inherit
          machineName
          inventory
          directory
          machineSettings
          ;
      }
    ) (inventory.machines or { });
in
{
  inherit buildInventory;
}
