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

            host = lib.mkOption {
              type = lib.types.str;
              description = "the restic server to backup to";
              example = "rest:https://host";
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
    in
    {

      # Load credentials for each job
      systemd.services = (
        lib.mapAttrs' (
          _: dest:
          lib.nameValuePair "restic-backups-${dest.name}" {
            serviceConfig.EnvironmentFile =
              if (lib.hasPrefix "s3" dest.host) then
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
            prompts.AWS_ACCESS_KEY_ID = { };
            prompts.AWS_SECRET_ACCESS_KEY = { };
            script = ''
              echo "AWS_ACCESS_KEY_ID=$(cat $prompts/AWS_ACCESS_KEY_ID)" >> $out/s3-credentials
              echo "AWS_SECRET_ACCESS_KEY=$(cat $prompts/AWS_SECRET_ACCESS_KEY)" >> $out/s3-credentials
            '';
          }
        ) (lib.filterAttrs (_: d: (lib.hasPrefix "s3" d.host)) config.clan.restic.destinations);

      services.restic.backups = (
        lib.mapAttrs' (
          _: dest:
          lib.nameValuePair dest.name {
            timerConfig = {
              OnCalendar = "01:05";
              Persistent = true;
              RandomizedDelaySec = "1h";
            };

            repository = "${dest.host}/${config.clan.core.settings.machine.name}";

            passwordFile = config.clan.core.vars.generators."restic-${machineName}".files."restic-repokey".path;

            pruneOpts = [
              "--keep-daily 7"
              "--keep-weekly 4"
              "--keep-monthly 12"
              "--keep-yearly 75"
            ];

            paths = lib.unique (
              lib.flatten (map (state: state.folders) (lib.attrValues config.clan.core.state))
            );

            exclude = dest.exclude;
            initialize = true;

            # extraBackupArgs = [
            # "--exclude-file=/etc/nixos/restic-ignore"
            # "--cacert TODO"
            # ];
          }
        ) config.clan.restic.destinations
      );
    };
}
