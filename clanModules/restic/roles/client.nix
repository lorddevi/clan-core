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
              example = "rest:https://host:8000";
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
    description = ''
      destinations where the machine should be backuped to
    '';
  };

  config =
    let
machinName = config.clan.core.settings.machine.name;
    in
    {

    # Load credentials for each job
    systemd.services = (
      lib.mapAttrs' (
        _: dest:
        lib.nameValuePair
          # Name
          "restic-job-${dest.name}"

          # Value
          {
            serviceConfig.LoadCredential = "restic-rest-pass:${
              config.clan.core.vars.generators."restic-${machinName}-${dest.name}".files."restic-rest-pass".path
            }";
            environment = {
              RESTIC_REST_USERNAME = dest.name;
              RESTIC_REST_PASSWORD = "%d/restic-rest-pass";
            };
          }
      ) config.clan.restic.destinations
    );

    clan.core.vars.generators = (
      lib.mapAttrs' (
        _: dest:
        lib.nameValuePair
          # Name
          "restic-${machinName}-${dest.name}"

          # Value
          {
            files."restic-rest-pass" = { };
            files."restic-repokey" = { };

            share = true;
            # files."restic-repokey" = { };

            runtimeInputs = [
              pkgs.xkcdpass
              pkgs.apacheHttpd
            ];

            script = ''
              xkcdpass -n 4 -d - > "$out/restic-rest-pass"
              xkcdpass -n 4 -d - > "$out/restic-repokey"
              cat "$out/restic-rest-pass" | htpasswd -B -c -i "$out/htpasswd" ${dest.name}
            '';
          }
      ) config.clan.restic.destinations
    );

    services.restic.backups = (
      lib.mapAttrs' (
        _: dest:
        lib.nameValuePair dest.name {
          timerConfig = {
            OnCalendar = "01:05";
            Persistent = true;
            RandomizedDelaySec = "1h";
          };

          # rest:https://host:8000/ahorn/local-nas
          repository = "${dest.host}/${config.clan.core.settings.machine.name}/${dest.name}";

          passwordFile = config.clan.core.vars.generators."restic-${dest.name}".files."restic-repokey".path;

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

  # config = {
  #
  #   # Destinations
  #   clan.restic.destinations =
  #     let
  #       destinations = builtins.map (serverName: {
  #         name = serverName;
  #         value = {
  #           repo = "restic@${serverName}:/var/lib/restic/${machineName}";
  #         };
  #       }) allServers;
  #     in
  #     (builtins.listToAttrs destinations);
  #
  # };
}
