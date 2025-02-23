{ lib, options, ... }:
let
  # {
  #   roles = {
  #     client = {
  #       machines = [
  #         "camina_machine"
  #         "vi_machine"
  #       ];
  #     };
  #     server = {
  #       machines = [ "vyr_machine" ];
  #     };
  #   };
  # }
  submodule =
    m:
    lib.types.submoduleWith {
      modules = lib.toList m;
    };
  instanceModule =
    serviceName:
    (
      { interfaceModule, ... }:
      {
        options.roles = lib.mkOption {
          description = ''
            Configuration for a service instance.

            Specific roles describe the membership of foreign machines.

            ```nix
            { # Configuration for an instance
              roles.<roleName>.machines = [ # List of machines ];
            }
            ```
          '';

          type = lib.types.attrsOf machinesList;
        };
        options.instanceConfig = lib.mkOption {
          default = { };
          type = lib.types.submoduleWith {
            modules = [
              interfaceModule
              {
                options = options.clan.${serviceName} or { };
              }
            ];
            # Forward the interface definition of clan.borgbackup to <instanceName>.instanceConfig;
            # options = options.clan.${serviceName};
          };
        };
      }
    );

  serviceModule = (
    { name, config, ... }:
    {
      options = {
        instances = lib.mkOption {
          type = lib.types.attrsOf (
            lib.types.submoduleWith {
              specialArgs = {
                interfaceModule = config.interface;
              };
              modules = [
                (instanceModule name)
              ];
            }
          );
        };
        interface = lib.mkOption {
          type = lib.types.deferredModule;
        };
      };
    }
  );

  machinesList = lib.types.submodule {
    options.machines = lib.mkOption {
      description = ''
        List of machines that are part of a role.

        ```nix
        { # Configuration for an instance
          roles.<roleName>.machines = [ # List of machines ];
        }
        ```
      '';
      type = lib.types.listOf lib.types.str;
    };
  };
in
{
  options.clan.inventory.services = lib.mkOption {
    default = { };
    description = ''
      Configuration for each inventory service.

      Each service can have multiple instances as follows:

      ```
      {serviceName}.instances.{instanceName} = { # Configuration for an instance }
      ```
    '';
    type = lib.types.attrsOf (submodule serviceModule);
  };
  options.clan.inventory.assertions = lib.mkOption {
    default = { };
    internal = true;
    visible = false;
    type = lib.types.attrsOf (
      # TODO: use NixOS upstream type
      lib.types.submodule {
        options = {
          assertion = lib.mkOption {
            type = lib.types.bool;
          };
          message = lib.mkOption {
            type = lib.types.str;
          };
        };
      }
    );
  };
}
