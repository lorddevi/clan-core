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

            target-ip = lib.mkOption {
              type = lib.types.nullOr lib.types.str;
              default = null;
              description = "the restic server's ip to use";
              example = "129.1.1.2";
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

      cfg = config.clan.restic;

      destHost =
        dest:
        if dest.external-target != null then
          dest.external-target
        else
          "rest:https://${dest.target}.restic:8124";

      ca-cert = config.clan.core.settings.directory + "/vars/shared/restic-cert/restic-cert/value";
    in
    {

      environment.systemPackages = [

        (pkgs.writeShellApplication {
          name = "restic-create";
          runtimeInputs = [ config.systemd.package ];
          text = ''
            ${lib.concatMapStringsSep "\n" (dest: ''
              systemctl start restic-backups-${dest.name}
            '') (lib.attrValues cfg.destinations)}
          '';
        })
        (pkgs.writeShellApplication {
          name = "restic-list";
          runtimeInputs = [ pkgs.jq ];
          text = lib.concatMapStringsSep "\n" (dest: ''
            /run/current-system/sw/bin/restic-${dest.name} snapshots --json | \
            jq '[.[] | {"name": ("${dest.name}::${destHost dest}::" + .short_id)}]'
          '') (lib.attrValues cfg.destinations);
        })
        (pkgs.writeShellApplication {
          name = "restic-restore";
          runtimeInputs = [ pkgs.gawk ];
          text = ''

            job_name=$(echo "$NAME" | awk -F'::' '{print $1}')
            repo_name=$(echo "$NAME" | awk -F'::' '{print $2}')
            backup_name=$(echo "$NAME" | awk -F'::' '{print $3}')

            echo "Restoring $backup_name from $job_name::$repo_name"

            if [[ ! -x /run/current-system/sw/bin/restic-"$job_name" ]]; then
              echo "restic-$job_name not found: Backup name is invalid" >&2
              exit 1
            fi

            include_file=$(mktemp)
            echo "$FOLDERS" | tr ':' '\n' > "$include_file"

            /run/current-system/sw/bin/restic-"$job_name" restore "$backup_name" \
            --target "/tmp/test" --include-file "$include_file" >&2

            rm "$include_file"

          '';
        })
      ];

      clan.core.backups.providers.restic = {
        list = "restic-list";
        create = "restic-create";
        restore = "restic-restore";
      };

      # Add all targets that have a target IP to /etc/hosts as
      # "<ip> <hostname>.restic"
      networking.extraHosts = (
        lib.concatStringsSep "\n" (
          lib.attrValues (
            lib.mapAttrs (name: value: "${value.target-ip}
          ${value.target}.restic") (
              lib.filterAttrs (_: dest: dest.target-ip != null) config.clan.restic.destinations
            )
          )
        )
      );

      # Load credentials for each job
      # systemd.services = (
      #   lib.mapAttrs' (
      #     _: dest:
      #     lib.nameValuePair "restic-backups-${dest.name}" {
      #
      #       environment = if dest.external-target != null then { } else { RESTIC_CACERT = ca-cert; };
      #
      #       serviceConfig.EnvironmentFile =
      #         if (lib.hasPrefix "s3" (destHost dest)) then
      #           [ config.clan.core.vars.generators."restic-s3-${dest.name}".files."s3-credentials".path ]
      #         else
      #           [ config.clan.core.vars.generators."restic-${machineName}".files."restic-rest-env".path ];
      #     }
      #   ) config.clan.restic.destinations
      # );

      clan.core.vars.generators =
        {
          "restic-${machineName}" = mkGen machineName;
        }
        # Generators for external S3 hosts
        // lib.mapAttrs' (
          _: dest:
          lib.nameValuePair "restic-s3-${dest.name}" {
            files."s3-credentials" = { };
            prompts.AWS_ACCESS_KEY_ID = {
              persist = false;
            };
            prompts.AWS_SECRET_ACCESS_KEY = {
              persist = false;
            };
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

              environmentFile =
                if (lib.hasPrefix "s3" (destHost dest)) then
                  config.clan.core.vars.generators."restic-s3-${dest.name}".files."s3-credentials".path
                else
                  config.clan.core.vars.generators."restic-${machineName}".files."restic-rest-env".path;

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
