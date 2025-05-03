{ config, lib, pkgs, ... }: {
  options.clan.restic.destinations = lib.mkOption {
    type = lib.types.attrsOf (lib.types.submodule ({ name, ... }: {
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

        externalTarget = lib.mkOption {
          type = lib.types.submodule {
            options = {
              connectionString = lib.mkOption {
                type = lib.types.nullOr lib.types.str;
                description = "connection string for the external host";
                example = "s3:https://xxx.backblazeb2.com/my-bucket";
              };
              rclone = lib.mkOption {
                default = { };
                type = lib.types.submodule {
                  options = {
                    host = lib.mkOption {
                      type = lib.types.nullOr lib.types.str;
                      default = null;
                      description = "the ssh host name to use";
                      example = "myserver";
                    };
                    user = lib.mkOption {
                      type = lib.types.nullOr lib.types.str;
                      default = null;
                      description = "the ssh user name to use";
                      example = "user";
                    };
                    port = lib.mkOption {
                      type = lib.types.nullOr lib.types.int;
                      default = null;
                      description = "the ssh port to use";
                      example = "22";
                    };
                  };
                };
              };
            };
          };
        };

        target = lib.mkOption {
          type = lib.types.str;
          description = "the restic server (machine name) to backup to";
          example = "myserver";
        };

        targetIp = lib.mkOption {
          type = lib.types.nullOr lib.types.str;
          default = null;
          description = "the restic server's ip to use";
          example = "129.1.1.2";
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
    }));
    default = { };
    description = "destinations where the machine should be backuped to";
  };

  config = let
    machineName = config.clan.core.settings.machine.name;
    mkGen = (import ../shared.nix { inherit pkgs; }).mkResticGenerator;

    cfg = config.clan.restic;

    destHost = dest:
      if dest.externalTarget != null then
        dest.externalTarget.connectionString
      else
        "rest:https://${dest.target}.restic:8124";
  in {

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
          jq '[.[] | {"name": ("(" + .time + ") ${dest.name}::${
            destHost dest
          }::" + .short_id)}]'
        '') (lib.attrValues cfg.destinations);
      })
      (pkgs.writeShellApplication {
        name = "restic-restore";
        runtimeInputs = [ pkgs.gawk ];
        text = ''

          job_name=$(echo "$NAME" | awk -F'::' '{print $1}')
          repo_name=$(echo "$NAME" | awk -F'::' '{print $2}')
          backup_name=$(echo "$NAME" | awk -F'::' '{print $3}')

          echo "Restoring $backup_name from $job_name::$repo_name" >&2

          if [[ ! -x /run/current-system/sw/bin/restic-"$job_name" ]]; then
            echo "restic-$job_name not found: Backup name is invalid" >&2
            exit 1
          fi

          include_file=$(mktemp)
          echo "$FOLDERS" | tr ':' '\n' > "$include_file"

          /run/current-system/sw/bin/restic-"$job_name" restore "$backup_name" \
            --target "/" --include-file "$include_file" >&2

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
    networking.extraHosts = (lib.concatStringsSep "\n" (lib.attrValues
      (lib.mapAttrs (name: value: "${value.targetIp} ${value.target}.restic")
        (lib.filterAttrs (_: dest: dest.targetIp != null)
          config.clan.restic.destinations))));

    clan.core.vars.generators = {
      "restic-${machineName}" = mkGen machineName;
    }
    # Generators for external SSH hosts
      // lib.mapAttrs' (_: dest:
        lib.nameValuePair "restic-ssh-${dest.name}" {
          files."restic.ssh.pub".secret = false;
          files."restic.ssh" = { };
          runtimeInputs = [ pkgs.coreutils pkgs.openssh ];
          script = ''
            ssh-keygen -t ed25519 -N "" -f "$out/restic.ssh"
          '';
        }) (lib.filterAttrs (_: d:
          (lib.hasPrefix "sftp" (destHost d))
          || (lib.hasPrefix "rclone" (destHost d)))
          config.clan.restic.destinations)
        # Generators for external S3 hosts
      // lib.mapAttrs' (_: dest:
        lib.nameValuePair "restic-s3-${dest.name}" {
          files."s3-credentials" = { };
          prompts.AWS_ACCESS_KEY_ID.persist = false;
          prompts.AWS_SECRET_ACCESS_KEY.persist = false;
          script = ''
            echo "AWS_ACCESS_KEY_ID=$(cat $prompts/AWS_ACCESS_KEY_ID)" >> $out/s3-credentials
            echo "AWS_SECRET_ACCESS_KEY=$(cat $prompts/AWS_SECRET_ACCESS_KEY)" >> $out/s3-credentials
          '';
        }) (lib.filterAttrs (_: d: (lib.hasPrefix "s3" (destHost d)))
          config.clan.restic.destinations);

    services.restic.backups = (lib.mapAttrs' (_: dest:
      lib.nameValuePair dest.name {
        timerConfig = {
          OnCalendar = "01:05";
          Persistent = true;
          RandomizedDelaySec = "1h";
        };

        repository =
          "${destHost dest}/${config.clan.core.settings.machine.name}";

        passwordFile =
          config.clan.core.vars.generators."restic-${machineName}".files."restic-repokey".path;

        environmentFile = if (lib.hasPrefix "s3" (destHost dest)) then
          config.clan.core.vars.generators."restic-s3-${dest.name}".files."s3-credentials".path
        else
          config.clan.core.vars.generators."restic-${machineName}".files."restic-rest-env".path;

        pruneOpts = [
          "--keep-daily 7"
          "--keep-weekly 4"
          "--keep-monthly 12"
          "--keep-yearly 75"
        ];

        extraOptions = if dest ? externalTarget.rclone.host then
          let
            host = dest.externalTarget.rclone.host;
            user = if dest.externalTarget.rclone.user != null then
              dest.externalTarget.rclone.user
            else
              "root";
            port = if dest.externalTarget.rclone.port != null then
              dest.externalTarget.rclone.port
            else
              22;
          in [
            "rclone.program='ssh -p ${toString port} -i ${
              config.clan.core.vars.generators."restic-ssh-${dest.name}".files."restic.ssh".path
            } ${user}@${host} rclone'"
          ]
        else
          [ ];

        paths = lib.unique (lib.flatten
          (map (state: state.folders) (lib.attrValues config.clan.core.state)));

        exclude = dest.exclude;
        initialize = true;

      }) config.clan.restic.destinations);
  };
}
