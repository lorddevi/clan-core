{
  config,
  lib,
  pkgs,
  ...
}:
{
  options.clan.restic.destinations = lib.mkOption {
    type = lib.types.attrsOf (
      lib.types.submodule (
        { name, ... }:
        {
          options = {
            name = lib.mkOption {
              type = lib.types.strMatching "^[a-zA-Z0-9._-]+$";
              default = name;
              description = "the name of the backup job";
            };

            machineName = lib.mkOption {
              type = lib.types.str;
              internal = true;
              default = config.clan.core.settings.machine.name;
            };

            external-target = lib.mkOption {
              type = lib.types.nullOr lib.types.str;
              default = null;
              description = "the restic server (machine name) to backup to";
              example = "myserver";
            };

            target = lib.mkOption {
              type = lib.types.str;
              description = "the restic server (machine name) to backup to";
              example = "myserver";
            };

            extraPaths = lib.mkOption {
              type = lib.types.listOf lib.types.str;
              example = [ "/home/pinpox/Documents" ];
              default = [ ];
              description = ''
                Additional directories/files to include in the backup.
              '';
            };

            exclude = lib.mkOption {
              type = lib.types.listOf lib.types.str;
              example = [ "*.pyc" ];
              default = [ ];
              description = ''
                Directories/Files to exclude from the backup.
                Use * as a wildcard.
              '';
            };
          };
        }
      )
    );
    default = { };
    description = "destinations where the machine should be backuped to";
  };

  config =
    let
      machineName = config.clan.core.settings.machine.name;
      mkGen = (import ../shared.nix { inherit pkgs; }).mkResticGenerator;

      destHost =
        dest:
        if dest.external-target != null then
          dest.external-target
        else
          "rest:https://${dest.target}.restic:8124";

      # # Instances might be empty, if the module is not used via the inventory
      # instances = config.clan.inventory.services.restic or { };
      #
      # # Find all servers
      # server-hostnames = lib.foldlAttrs (
      #   acc: _instanceName: instanceConfig:
      #   acc
      #   ++ (
      #     if (builtins.elem machineName instanceConfig.roles.client.machines) then
      #       instanceConfig.roles.server.machines
      #     else
      #       [ ]
      #   )
      # ) [ ] instances;
      #
      ca-cert = config.clan.core.settings.directory + "/vars/shared/restic-cert/restic-cert/value";
    in
    {

      # TODO: How do I get the hostnames+IPs of all servers here?
      networking.extraHosts = ''
        192.168.101.221 birne.restic
      '';

      # Load credentials for each job
      systemd.services = (
        lib.mapAttrs' (
          _: dest:
          lib.nameValuePair "restic-backups-${dest.name}" {

            environment = if dest.external-target != null then { } else { RESTIC_CACERT = ca-cert; };

            serviceConfig.EnvironmentFile =
              if (lib.hasPrefix "s3" (destHost dest)) then
                [ config.clan.core.vars.generators."restic-s3-${dest.name}".files."s3-credentials".path ]
              else
                [ config.clan.core.vars.generators."restic-${machineName}".files."restic-rest-env".path ];
          }
        ) config.clan.restic.destinations
      );

      clan.core.vars.generators =
        {
          "restic-${machineName}" = mkGen machineName;
        }
        # Generators for external S3 hosts
        // lib.mapAttrs' (
          _: dest:
          lib.nameValuePair "restic-s3-${dest.name}" {
            files."s3-credentials" = { };
            prompts.AWS_ACCESS_KEY_ID = { persist = false;};
            prompts.AWS_SECRET_ACCESS_KEY = { persist =false;};
            script = ''
              echo "AWS_ACCESS_KEY_ID=$(cat $prompts/AWS_ACCESS_KEY_ID)" >> $out/s3-credentials
              echo "AWS_SECRET_ACCESS_KEY=$(cat $prompts/AWS_SECRET_ACCESS_KEY)" >> $out/s3-credentials
            '';
          }
        ) (lib.filterAttrs (_: d: (lib.hasPrefix "s3" (destHost d))) config.clan.restic.destinations);

      services.restic.backups =

        (
          lib.mapAttrs' (
            _: dest:
            lib.nameValuePair dest.name {
              timerConfig = {
                OnCalendar = "01:05";
                Persistent = true;
                RandomizedDelaySec = "1h";
              };

              repository = "${destHost dest}/${config.clan.core.settings.machine.name}";

              passwordFile = config.clan.core.vars.generators."restic-${machineName}".files."restic-repokey".path;

              pruneOpts = [
                "--keep-daily 7"
                "--keep-weekly 4"
                "--keep-monthly 12"
                "--keep-yearly 75"
              ];

              paths = lib.unique (
                (lib.flatten (map (state: state.folders) (lib.attrValues config.clan.core.state)))
                ++ dest.extraPaths
              );

              exclude = dest.exclude;
              initialize = true;

            }
          ) config.clan.restic.destinations
        );
    };
}
