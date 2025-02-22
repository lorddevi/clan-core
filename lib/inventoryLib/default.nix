{lib, ...}:
let
  loadModuleForClassCheck =
    m:
      if lib.isFunction m then
    let
      args = lib.functionArgs m;
    in
      m args
    else
      m;

  getModuleClass = module:
    let
      loadedModule = loadModuleForClassCheck (module);
    in
      if (loadedModule) ? _class then loadedModule._class else null;
  /**
    Resolves all members of a service instance to plain machine names based on tags.

    If one of the tags does not match any machine, a warning is printed and the tag is ignored.

    # Inputs
    - `serviceName` (string): The name of the service.
    - `instanceName` (string): The name of the instance.
    - `roleName` (string): The name of the role.
    - `inventory` (Inventory): The inventory.
    - `members` ({ machines :: [string], tags :: [string] }): The declared members of the role.

    # Returns

    Attribute set with the following attributes:
    - `machines` (list of string): The resolved machine names.
  */
  resolveTags =
    # Inventory, { machines :: [string], tags :: [string] }
    # -> { machines :: [string] }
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

    /**
    Collects all machines of a role over all service instances of one service.

    # Inputs
    - `resresolvedRolesPerInstance`: The resolved roles per instance.
        { ${instanceName} :: { ${roleName} :: { machines :: listOf string; } } }

    # Returns

    `{ ${roleName} :: listOf string }`
    */
    getMachinesRoles = resolvedRolesPerInstance: builtins.zipAttrsWith (
      _n: vs:
      let
        flat = builtins.foldl' (acc: s: acc ++ s.machines) [ ] vs;
      in
      lib.unique flat
    ) (builtins.attrValues resolvedRolesPerInstance);

    /**
    Resolves all imports for a service based on the service configuration.
    This is used for clanModules that dont use `_class = "clan.service"`
    */
    legacyResolveImports =
      {
        inventory,
        directory,
        supportedRoles,
        resolvedRolesPerInstance,
        serviceConfigs,
        serviceName,
        machineName,
        getRoleFile,
      }:
     # lib.throwIfNot (lib.isString machineName) "shit"

      (lib.foldlAttrs (
        # : [ Modules ] -> String -> ServiceConfig -> [ Modules ]
        acc2: instanceName: serviceConfig:
        let
          resolvedRoles = resolvedRolesPerInstance.${instanceName};
          # debug = msg: v: builtins.trace "${msg} ${builtins.toJSON v}" v;
          isInService = (builtins.any (members: builtins.elem machineName members.machines) (
            builtins.attrValues resolvedRoles
          ));

          # all roles where the machine is present
          machineRoles = builtins.attrNames (
            lib.filterAttrs (_role: roleConfig: builtins.elem machineName roleConfig.machines) resolvedRoles
          );

          machineServiceConfig = (serviceConfig.machines.${machineName} or { }).config or { };
          globalConfig = serviceConfig.config or { };

          globalExtraModules = serviceConfig.extraModules or [ ];
          machineExtraModules = serviceConfig.machines.${machineName}.extraModules or [ ];
          roleServiceExtraModules = builtins.foldl' (
            acc: role: acc ++ serviceConfig.roles.${role}.extraModules or [ ]
          ) [ ] machineRoles;

          # TODO: maybe optimize this don't lookup the role in inverse roles. Imports are not lazy
          roleModules = builtins.map (
            role:
            if builtins.elem role supportedRoles && inventory.modules ? ${serviceName} then
              getRoleFile role
            else
              throw "Module ${serviceName} doesn't have role: '${role}'. Role: ${
                inventory.modules.${serviceName}
              }/roles/${role}.nix not found."
          ) machineRoles;

          roleServiceConfigs = builtins.filter (m: m != { }) (
            builtins.map (role: serviceConfig.roles.${role}.config or { }) machineRoles
          );

          extraModules = map (s: if builtins.typeOf s == "string" then "${directory}/${s}" else s) (
            globalExtraModules ++ machineExtraModules ++ roleServiceExtraModules
          );
        in
        if !(serviceConfig.enabled or true) then
          acc2
        else if isInService then
          acc2
          ++ [
            {
              imports = roleModules ++ extraModules;
              clan.inventory.services.${serviceName}.${instanceName} = {
                roles = resolvedRoles;
                # TODO: Add inverseRoles to the service config if needed
                # inherit inverseRoles;
              };
            }
            (lib.optionalAttrs (globalConfig != { } || machineServiceConfig != { } || roleServiceConfigs != [ ])
              {
                clan.${serviceName} = lib.mkMerge (
                  [
                    globalConfig
                    machineServiceConfig
                  ]
                  ++ roleServiceConfigs
                );
              }
            )
          ]
        else
          acc2
      ) [ ] (serviceConfigs));

in {
  inherit resolveTags getMachinesRoles legacyResolveImports getModuleClass;
}
