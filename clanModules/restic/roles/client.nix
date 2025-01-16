{
  config,
  lib,
  pkgs,
  ...
}:
let
  # Instances might be empty, if the module is not used via the inventory
  instances = config.clan.inventory.services.restic or { };

  # roles = { ${role_name} :: { machines :: [string] } }
  allServers = lib.foldlAttrs (
    acc: _instanceName: instanceConfig:
    acc
    ++ (
      if builtins.elem machineName instanceConfig.roles.client.machines then
        instanceConfig.roles.server.machines
      else
        [ ]
    )
  ) [ ] instances;

  machineName = config.clan.core.settings.machine.name;

  cfg = config.clan.restic;

  preBackupScript = ''
    declare -A preCommandErrors

    ${lib.concatMapStringsSep "\n" (
      state:
      lib.optionalString (state.preBackupCommand != null) ''
        echo "Running pre-backup command for ${state.name}"
        if ! /run/current-system/sw/bin/${state.preBackupCommand}; then
          preCommandErrors["${state.name}"]=1
        fi
      ''
    ) (lib.attrValues config.clan.core.state)}

    if [[ ''${#preCommandErrors[@]} -gt 0 ]]; then
      echo "pre-backup commands failed for the following services:"
      for state in "''${!preCommandErrors[@]}"; do
        echo "  $state"
      done
      exit 1
    fi
  '';
in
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
            repo = lib.mkOption {
              type = lib.types.str;
              description = "the restic server/repository to backup to";
              example = "rest:https://host:8000/my_backup_repo";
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

  config = {

    # mapAttrs' (name: value: nameValuePair ("foo_" + name) ("bar-" + value))
    #    { x = "a"; y = "b"; }
    # => { foo_x = "bar-a"; foo_y = "bar-b"; }

    # Load credentials for each job
    systemd.services = (
      lib.mapAttrs' (
        name: dest:
        lib.nameValuePair
          # Name
          "restic-job-${name}"

          # Value
          {
            serviceConfig.LoadCredential = "restic-rest-pass:${
              config.clan.core.vars.generators."restic-${name}".files."restic-rest-pass".path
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
        name: dest:
        lib.nameValuePair
          # Name
          "restic-${name}"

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
              cat "$out/restic-rest-pass" | htpasswd -B -c -i "$out/htpasswd" ${name}
            '';
          }
      ) config.clan.restic.destinations
    );

    services.restic.backups = (
      lib.mapAttrs' (
        name: dest:
        lib.nameValuePair name {
          timerConfig = {
            OnCalendar = "01:05";
            Persistent = true;
            RandomizedDelaySec = "1h";
          };

          repository = dest.repo;

          passwordFile = config.clan.core.vars.generators."restic-${name}".files."restic-repokey".path;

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
