{ packages }:
{ ... }:
{
  _class = "clan.service";
  manifest.name = "clan-core/restic";
  manifest.description = "Restic backups";

  roles.server = {
    interface =
      { lib, ... }:
      {
        options = {
          reposDirectory = lib.mkOption {
            type = lib.types.str;
            default = "/var/lib/restic/server/repos";
            description = "The directory where the restic repositories are stored.";
          };

          pullBackupClients = lib.mkOption {
            type = lib.types.attrsOf (
              lib.types.submodule {
                # TODO: Options per client we pull from?
              }
            );
            default = { };
            description = "Clients this server should actively pull backups from.";
          };
        };
      };

    perInstance =
      {
        settings,
        machine,
        roles,
        lib,
        ...
      }:
      {
        nixosModule =
          { config, pkgs, ... }:

          let
            resticClientForceCommand = pkgs.writeShellScriptBin "accept-restic-client" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              machine="$1"
              repo="${settings.reposDirectory}/$machine/"

              exec "${pkgs.rclone}/bin/rclone" --config "" serve restic --stdio --append-only "$repo"
            '';

            resticAdminForceCommand = pkgs.writeShellScriptBin "accept-restic-admin" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              # Admin clients specify the target repo using ssh client arguments
              repo="$SSH_ORIGINAL_COMMAND"

              if [[ -z "$repo" || "$repo" == "." || "$repo" == ".." || "$repo" == *"/"* ]]; then
                >&2 echo "Invalid repo name '$repo'"
                exit 1
              fi

              repo="${settings.reposDirectory}/$repo/"

              exec "${pkgs.rclone}/bin/rclone" --config "" serve restic --stdio "$repo"
            '';

            authorizedKeyEntry =
              package: type: machine:
              let
                keyFile =
                  config.clan.core.settings.directory
                  + "/vars/per-machine/${machine}/restic-ssh-${type}/restic.ssh.pub/value";
                keyString = builtins.readFile keyFile;

              in
              ''command="${package}/bin/accept-restic-${type} ${machine}" ${keyString}'';

            clientAuthorizedKeyEntry = authorizedKeyEntry resticClientForceCommand "client";
            adminAuthorizedKeyEntry = authorizedKeyEntry resticAdminForceCommand "admin";

            resticPullBackupReceivingSocket =
              machine: _:
              lib.nameValuePair "restic-${machine}-pull-backup-receiving-socket" {
                unitConfig = {
                  Description = "Restic pull backup receiving socket for ${machine}";
                  PartOf = "restic-${machine}-pull-backup-receiving-socket@.service";
                };
                socketConfig = {
                  ListenStream = "/run/restic/pull-sockets/clients/${machine}.sock";
                  RuntimeDirectory = "restic/pull-sockets/clients";
                  SocketUser = "restic-push";
                  SocketGroup = "restic";
                  SocketMode = "0660";
                  RemoveOnStop = true;
                  Accept = true;
                };
                wantedBy = [ "sockets.target" ];
              };

            resticPullBackupReceivingService =
              machine: _:
              let
                repoPath = "${settings.reposDirectory}/${machine}/";

                serviceCommand = pkgs.writeShellScriptBin "accept-pull-restic-backup" ''
                  #!${pkgs.bash}/bin/bash

                  set -euo pipefail

                  repo="$1"

                  >&2 echo "Starting rclone server for ${machine}"

                  exec "${pkgs.rclone}/bin/rclone" \
                    serve restic \
                    --config "" \
                    --stdio \
                    --append-only \
                    "$repo"
                '';

              in
              lib.nameValuePair "restic-${machine}-pull-backup-receiving-socket@" {
                unitConfig.Description = "Restic pull backup receiving service for ${machine}";
                serviceConfig = {
                  Type = "exec";
                  ExecStart = ''${serviceCommand}/bin/accept-pull-restic-backup "${repoPath}"'';
                  User = "restic-push";
                  Group = "restic";
                  StandardInput = "socket";
                  StandardOutput = "socket";
                  StandardError = "journal";
                  RemainAfterExit = false;
                  NoNewPrivileges = true;
                  PrivateTmp = true;
                  ProtectSystem = "strict";
                  ProtectHome = true;
                  ReadWritePaths = [
                    settings.reposDirectory
                    repoPath
                  ];
                };
                wantedBy = [ ];
              };

            pullSshClient = pkgs.writeShellScriptBin "clan-restic-pull-ssh-client" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              exec "${pkgs.openssh}/bin/ssh" \
                -o PreferredAuthentications=publickey \
                -o PasswordAuthentication=no \
                -i "${config.clan.core.vars.generators.restic-ssh-pull-server.files."restic.ssh".path}" \
                "$@"
            '';

            pullBackupsFrom = pkgs.writeShellScriptBin "clan-restic-pull-backups-from" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              client="$1"

              exec "${pullSshClient}/bin/clan-restic-pull-ssh-client" \
                -R "/run/restic/pull-sockets/servers/${machine.name}.sock:/run/restic/pull-sockets/clients/$client.sock" \
                "restic-pull@$client"
            '';

          in
          {
            config = {
              services.openssh.enable = true;

              users = {
                groups.restic = { };

                users.restic-push = {
                  isNormalUser = true;
                  hashedPassword = null;
                  group = "restic";
                  openssh.authorizedKeys.keys =
                    (builtins.map clientAuthorizedKeyEntry (builtins.attrNames roles.client.machines))
                    ++ (builtins.map adminAuthorizedKeyEntry (builtins.attrNames roles.admin.machines));
                };
              };

              clan.core.vars.generators.restic-ssh-pull-server = {
                files."restic.ssh.pub".secret = false;
                files."restic.ssh" = {
                  owner = "restic-push";
                  group = "restic";
                  mode = "0400";
                };
                runtimeInputs = [ pkgs.openssh ];
                script = ''ssh-keygen -t ed25519 -N "" -C "" -f "$out"/restic.ssh'';
              };

              systemd.sockets = lib.mkIf (settings.pullBackupClients != { }) (
                lib.attrsets.mapAttrs' resticPullBackupReceivingSocket settings.pullBackupClients
              );

              systemd.services = lib.mkIf (settings.pullBackupClients != { }) (
                lib.attrsets.mapAttrs' resticPullBackupReceivingService settings.pullBackupClients
              );

              systemd.tmpfiles.settings."restic-repos" =
                let
                  clients = builtins.attrNames roles.client.machines;
                  folders = builtins.map (repo: "${settings.reposDirectory}/${repo}") ([ "" ] ++ clients);
                in
                lib.attrsets.genAttrs folders (_: {
                  d.user = "restic-push";
                  d.group = "restic";
                  d.mode = "0770";
                });

              # Include commands in system packages so they can also be used from user shells (for debugging/testing)
              environment.systemPackages = [
                pullBackupsFrom
                pullSshClient
              ];
            };
          };
      };
  };

  roles.client = {
    interface =
      { lib, ... }:
      {
        options = {
          cacheDirectory = lib.mkOption {
            type = lib.types.str;
            default = "/var/lib/restic/client/cache";
            description = "The directory where the restic client caches fs info about backed up paths.";
          };

          backups = lib.mkOption {
            type = lib.types.attrsOf (
              lib.types.submodule (
                let
                  jobConfig = lib.types.submodule {
                    options = {
                      # TODO: Systemd scheduling options (only useful for push backups)
                      # TODO: Restic tags
                    };
                  };

                in
                { ... }:
                {
                  options = {
                    path = lib.mkOption {
                      type = lib.types.path;
                      description = "The path to back up";
                    };

                    pushServers = lib.mkOption {
                      type = lib.types.attrsOf jobConfig;
                      default = { };
                      description = "The servers we want to send this backup to (actively)";
                    };

                    pullServers = lib.mkOption {
                      type = lib.types.attrsOf jobConfig;
                      default = { };
                      description = "The servers we want to send this backup to (on pull)";
                    };
                  };
                }
              )
            );
            default = { };
            description = "Restic backup jobs to run on this client";
          };
        };
      };

    perInstance =
      {
        settings,
        machine,
        roles,
        ...
      }:
      {
        nixosModule =
          {
            config,
            pkgs,
            lib,
            ...
          }:

          let
            sshClient = pkgs.writeShellScriptBin "clan-restic-ssh-client" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              exec "${pkgs.openssh}/bin/ssh" \
                -o PreferredAuthentications=publickey \
                -o PasswordAuthentication=no \
                -i "${config.clan.core.vars.generators.restic-ssh-client.files."restic.ssh".path}" \
                "$@"
            '';

            socatClient = pkgs.writeShellScriptBin "clan-restic-socat-client" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              server="$1"

              exec "${pkgs.socat}/bin/socat" STDIO "UNIX-CONNECT:/run/restic/pull-sockets/servers/''${server}.sock"
            '';

            resticPushClient = pkgs.writeShellScriptBin "clan-restic-push-client" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              client="${machine.name}"
              repokey="${
                config.clan.core.vars.generators."restic-repokey-${machine.name}".files."restic.repokey".path
              }"

              server="$1"; shift

              exec "${pkgs.restic}/bin/restic" \
                  -o rclone.program='${sshClient}/bin/clan-restic-ssh-client' \
                  -o rclone.args="restic-push@$server" \
                  -r "rclone:$server:$client" \
                  --cache-dir="${settings.cacheDirectory}" \
                  --password-file="$repokey" \
                  "$@"
            '';

            resticPullClient = pkgs.writeShellScriptBin "clan-restic-pull-client" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              client="${machine.name}"
              repokey="${
                config.clan.core.vars.generators."restic-repokey-${machine.name}".files."restic.repokey".path
              }"

              server="$1"; shift

              exec "${pkgs.restic}/bin/restic" \
                  -o rclone.program="${socatClient}/bin/clan-restic-socat-client" \
                  -o rclone.args="$server" \
                  -r "rclone:$server" \
                  --cache-dir="${settings.cacheDirectory}" \
                  --password-file="$repokey" \
                  "$@"
            '';

            mkBackupScript =
              name: clientBinary:
              (pkgs.writeShellScriptBin "clan-restic-${name}-backup" ''
                #!${pkgs.bash}/bin/bash

                set -euo pipefail

                client="${machine.name}"
                repokey="${
                  config.clan.core.vars.generators."restic-repokey-${machine.name}".files."restic.repokey".path
                }"

                server="$1"; shift
                path="$1";   shift
                # All further arguments get passed to `restic backup` (necessary for e.g. --tag options)

                if [[ ! -d "$path" ]]; then
                  >&2 echo "'$path' is not a directory"
                  exit 1
                fi

                # Check if the repository has already been initialized or not
                # See also:
                # - https://restic.readthedocs.io/en/latest/075_scripting.html#check-if-a-repository-is-already-initialized
                # - https://restic.readthedocs.io/en/latest/075_scripting.html#exit-codes

                set +e
                "${clientBinary}" "$server" cat config &> /dev/null
                config_check="$?"
                set -e

                if [[ $config_check == 10 ]]; then
                  >&2 echo "Repository is not initialized yet. Initializing..."
                  "${clientBinary}" "$server" init --password-file="$repokey"
                fi

                >&2 echo "Backing up '$path'..."
                exec "${clientBinary}" "$server" backup "$path" "$@"
              '');

            pushBackup = mkBackupScript "push" "${resticPushClient}/bin/clan-restic-push-client";
            pullBackup = mkBackupScript "pull" "${resticPullClient}/bin/clan-restic-pull-client";

            flattenBackups =
              servers: backups:
              lib.concatLists (
                lib.mapAttrsToList (
                  backupName: backupCfg:
                  lib.mapAttrsToList (serverName: jobCfg: {
                    name = backupName;
                    server = serverName;
                    backupConfig = backupCfg;
                    jobConfig = jobCfg;
                  }) backupCfg."${servers}"
                ) backups
              );

            pushBackupsList = flattenBackups "pushServers" settings.backups;

            pullBackupsByServer = builtins.groupBy (item: item.server) (
              flattenBackups "pullServers" settings.backups
            );

            serverPushBackupCalls = lib.lists.map (
              backup:
              with backup;
              with backupConfig;
              with jobConfig;
              ''"${pushBackup}/bin/clan-restic-push-backup" "${server}" "${path}" || failed+="${name} (${server})"''
            ) pushBackupsList;

            pushBackups = pkgs.writeShellScriptBin "clan-restic-push-backups" (
              lib.strings.concatLines (
                [
                  ''
                    #!${pkgs.bash}/bin/bash

                    set -euo pipefail

                    client="${machine.name}"
                    repokey="${
                      config.clan.core.vars.generators."restic-repokey-${machine.name}".files."restic.repokey".path
                    }"

                    declare -a failed=()

                  ''
                ]
                ++ serverPushBackupCalls
                ++ [
                  ''

                    join() {
                      local IFS="$1"
                      shift
                      echo "$*"
                    }

                    if [[ "''${#failed[@]}" != 0 ]]; then
                      >&2 echo "The following backup jobs failed: $(join ', ' "''${failed[@]}")"
                      exit 1
                    else
                      >&2 echo "All backup jobs ran to completion"
                    fi
                  ''
                ]
              )
            );

            serverPullBackupCalls = lib.mapAttrsToList (
              server: backups:
              (lib.concatLines (
                [ ''"${server}")'' ]
                ++ (builtins.map (
                  backup:
                  with backup;
                  with backupConfig;
                  with jobConfig;
                  ''"${pullBackup}/bin/clan-restic-pull-backup" "${server}" "${path}" || failed+="${name}"''
                ) backups)
                ++ [
                  ''
                    ;;

                  ''
                ]
              ))
            ) pullBackupsByServer;

            pullBackups = pkgs.writeShellScriptBin "clan-restic-pull-backups" (
              lib.strings.concatLines (
                [
                  ''
                    #!${pkgs.bash}/bin/bash

                    set -euo pipefail

                    client="${machine.name}"
                    repokey="${
                      config.clan.core.vars.generators."restic-repokey-${machine.name}".files."restic.repokey".path
                    }"

                    declare -a failed=()
                    case "$1" in

                  ''
                ]
                ++ serverPullBackupCalls
                ++ [
                  ''

                    *) >&2 echo "Unknown server '$1'"; exit 1 ;;

                    esac

                    join() {
                      local IFS="$1"
                      shift
                      echo "$*"
                    }

                    if [[ "''${#failed[@]}" != 0 ]]; then
                      >&2 echo "The following backup jobs failed: $(join ', ' "''${failed[@]}")"
                      exit 1
                    else
                      >&2 echo "All backup jobs ran to completion"
                    fi
                  ''
                ]
              )
            );

            pullForceCommand = pkgs.writeShellScriptBin "clan-restic-pull-force-command" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              server="$1"
              service="restic-pull-backup@''${server}.service"
              start="$(${pkgs.coreutils}/bin/date +%s)"

              set +e
              systemctl start --wait "$service"
              exitcode="$?"

              journalctl --since "@$start" -u "$service"
              exit "$exitcode"
            '';

            pullServerAuthorizedKeyEntry =
              machine: _:
              let
                keyFile =
                  config.clan.core.settings.directory
                  + "/vars/per-machine/${machine}/restic-ssh-pull-server/restic.ssh.pub/value";
                keyString = builtins.readFile keyFile;

              in
              ''command="${pullForceCommand}/bin/clan-restic-pull-force-command ${machine}" ${keyString}'';

          in
          {
            # This is necessary so our pull attempts don't fail after the first time because
            # the first SSH connection initializes /run/restic/pull-sockets/servers/${server}.sock
            # and further connection attempts aren't able to do so anymore because `ssh` doesn't
            # clean up the socket file on shutdown.
            services.openssh.settings.StreamLocalBindUnlink = lib.mkIf (pullBackupsByServer != { }) true;

            clan.core.vars.generators.restic-ssh-client = {
              files."restic.ssh.pub".secret = false;
              files."restic.ssh" = {
                owner = "restic-client";
                group = "restic";
                mode = "0400";
              };
              runtimeInputs = [ pkgs.openssh ];
              script = ''ssh-keygen -t ed25519 -N "" -C "" -f "$out"/restic.ssh'';
            };

            clan.core.vars.generators."restic-repokey-${machine.name}" = {
              share = true; # So `admin` machines can use the key, too
              files."restic.repokey" = {
                owner = "restic-client";
                group = "restic";
                mode = "0440";
              };
              runtimeInputs = [ pkgs.xkcdpass ];
              script = ''xkcdpass -n 4 -d - > "$out"/restic.repokey'';
            };

            users = {
              groups.restic = { };

              users.restic-client = {
                isNormalUser = true;
                hashedPassword = null;
                group = "restic";
              };

              users.restic-pull = lib.mkIf (pullBackupsByServer != { }) {
                isNormalUser = true;
                hashedPassword = null;
                group = "restic";
                openssh.authorizedKeys.keys = lib.attrsets.mapAttrsToList pullServerAuthorizedKeyEntry roles.server.machines;
              };
            };

            systemd.services = {
              "restic-push-backups" = lib.mkIf (pushBackupsList != [ ]) {
                description = "Run restic push backups";
                serviceConfig = {
                  Type = "oneshot";
                  ExecStart = "${pushBackups}/bin/clan-restic-push-backups";
                  User = "restic-client";
                  Group = "restic";
                  RemainAfterExit = false;
                  AmbientCapabilities = [ "CAP_DAC_READ_SEARCH" ];
                  ReadWritePaths = [ "${settings.cacheDirectory}" ];
                  ReadOnlyPaths = [ "${config.users.users.restic-client.home}/.ssh" ];
                };
                wantedBy = [ ];
              };

              "restic-pull-backup@" = lib.mkIf (pullBackupsByServer != { }) {
                description = "Run restic pull backups to %i";
                serviceConfig = {
                  Type = "oneshot";
                  ExecStart = "${pullBackups}/bin/clan-restic-pull-backups %i";
                  User = "restic-pull";
                  Group = "restic";
                  RemainAfterExit = false;
                  AmbientCapabilities = [ "CAP_DAC_READ_SEARCH" ];
                };
                wantedBy = [ ];
              };
            };

            # Enable `rust-pull` user to start its systemd backup service.
            # Permissions for `org.freedesktop.systemd1.manage-units` are required to start services, see:
            # https://www.freedesktop.org/software/systemd/man/latest/org.freedesktop.systemd1.html#Security
            security.polkit = lib.mkIf (pullBackupsByServer != { }) {
              enable = true;
              extraConfig = ''
                polkit.addRule(function(action, subject) {
                    if (action.id == "org.freedesktop.systemd1.manage-units"
                     && action.lookup("unit").match(/^restic-pull-backup@.*\.service$/)
                     && subject.user == "restic-pull")
                    {
                        return polkit.Result.YES;
                    }
                });
              '';
            };

            systemd.tmpfiles.settings = {
              "restic-client-cache"."${settings.cacheDirectory}".d = {
                user = "restic-client";
                group = "restic";
                mode = "0770";
              };

              "restic-pull-sockets"."/run/restic/pull-sockets/servers".d = lib.mkIf (pullBackupsByServer != { }) {
                user = "restic-pull";
                group = "restic";
                mode = "0770";
              };
            };

            # Include commands in system packages so they can also be used from user shells (for debugging/testing)
            environment.systemPackages = [
              sshClient
              socatClient
              resticPushClient
              resticPullClient
              pushBackup
              pullBackup
              pushBackups
              pullBackups
            ];
          };
      };
  };

  roles.admin = {
    interface =
      { lib, ... }:
      {
        options = {
          backupCleanupSchedule =
            let
              # Custom type for restic duration strings or integers
              # Matches: 1y, 2m, 3w, 4d, 5h, 1y2m3w4d5h, etc.
              resticDurationRegex = "^([0-9]+y)?([0-9]+m)?([0-9]+w)?([0-9]+d)?([0-9]+h)?$";

              durationOrInt = lib.types.either lib.types.ints.positive (
                lib.types.addCheck lib.types.str (s: builtins.match resticDurationRegex s != null && s != "")
              );
            in
            lib.mkOption {
              type = lib.types.attrsOf (
                lib.types.attrsOf (
                  lib.types.submodule {
                    options = {
                      keep = lib.mkOption {
                        type = lib.types.submodule {
                          options = {
                            last = lib.mkOption {
                              type = lib.types.nullOr durationOrInt;
                              default = null;
                              description = "Number of most recent snapshots to keep, or duration string (e.g., '2d', '1y2m3w4d5h')";
                            };
                            hourly = lib.mkOption {
                              type = lib.types.nullOr durationOrInt;
                              default = null;
                              description = "Number of hourly snapshots to keep, or duration string (e.g., '2d', '1y2m3w4d5h')";
                            };
                            daily = lib.mkOption {
                              type = lib.types.nullOr durationOrInt;
                              default = null;
                              description = "Number of daily snapshots to keep, or duration string (e.g., '2d', '1y2m3w4d5h')";
                            };
                            weekly = lib.mkOption {
                              type = lib.types.nullOr durationOrInt;
                              default = null;
                              description = "Number of weekly snapshots to keep, or duration string (e.g., '2d', '1y2m3w4d5h')";
                            };
                            monthly = lib.mkOption {
                              type = lib.types.nullOr durationOrInt;
                              default = null;
                              description = "Number of monthly snapshots to keep, or duration string (e.g., '2d', '1y2m3w4d5h')";
                            };
                            yearly = lib.mkOption {
                              type = lib.types.nullOr durationOrInt;
                              default = null;
                              description = "Number of yearly snapshots to keep, or duration string (e.g., '2d', '1y2m3w4d5h')";
                            };
                          };
                        };
                        default = null;
                        description = "Retention policy for snapshots";
                      };

                      timerConfig = lib.mkOption {
                        type = lib.types.nullOr (lib.types.attrsOf lib.types.unspecified);
                        default = null;
                        description = "Systemd timer configuration.";
                      };

                      dryRun = lib.mkOption {
                        type = lib.types.bool;
                        default = false;
                        description = "Make cleanup jobs only print what they'd do if this was disabled (i.e. run `restic forget` with `--dry-run`)";
                      };

                      prune = lib.mkOption {
                        type = lib.types.bool;
                        default = true;
                        description = "Whether to enable pruning for this repository (i.e. run `restic forget` with `--prune`)";
                      };
                    };
                  }
                )
              );
              default = { };
              description = "Backup cleanup schedule configuration per server and client";
            };

          backupCheckSchedule =
            let
              # Allowed notations: all, 1/5, 20%, 1G
              dataSubsetRegex = "^(all)|([0-9]+/[0-9]+)|([0-9]+%)|([0-9]+(K|M|G|T))$";
              dataSubset = lib.types.strMatching dataSubsetRegex;

            in
            lib.mkOption {
              type = lib.types.attrsOf (
                lib.types.attrsOf (
                  lib.types.submodule {
                    options = {
                      readData = lib.mkOption {
                        type = lib.types.nullOr dataSubset;
                        default = null;
                        description = "A subset of content data to check during each run (with `--read-data` or `--read-data-subset`)";
                      };

                      timerConfig = lib.mkOption {
                        type = lib.types.nullOr (lib.types.attrsOf lib.types.unspecified);
                        default = null;
                        description = "Systemd timer configuration.";
                      };
                    };
                  }
                )
              );
              default = { };
              description = "Backup repo checking schedule configuration per server and client";
            };
        };
      };

    perInstance =
      { roles, settings, ... }:
      {
        nixosModule =
          {
            config,
            pkgs,
            lib,
            ...
          }:

          let
            machineRepoKey = machine: _: ''
              "${machine}") echo "${
                config.clan.core.vars.generators."restic-repokey-${machine}".files."restic.repokey".path
              }" ;;
            '';

            findRepoKey = pkgs.writeShellScriptBin "clan-restic-repo-key" (
              lib.strings.concatLines (
                [
                  ''
                    #!${pkgs.bash}/bin/bash

                    set -euo pipefail

                    case "$1" in

                  ''
                ]
                ++ (lib.attrsets.mapAttrsToList machineRepoKey roles.client.machines)
                ++ [
                  ''
                    *) >&2 echo "Unknown repo '$1'"; exit 1 ;;

                    esac
                  ''
                ]
              )
            );

            sshAdminClient = pkgs.writeShellScriptBin "clan-restic-ssh-admin" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              exec "${pkgs.openssh}/bin/ssh" \
                -o PreferredAuthentications=publickey \
                -o PasswordAuthentication=no \
                -i "${config.clan.core.vars.generators.restic-ssh-admin.files."restic.ssh".path}" \
                "$@"
            '';

            resticAdminClient = pkgs.writeShellScriptBin "clan-restic-admin" ''
              #!${pkgs.bash}/bin/bash

              set -euo pipefail

              server="$1"; shift
              client="$1"; shift
              repokey="$(${findRepoKey}/bin/clan-restic-repo-key "$client")"

              exec "${pkgs.restic}/bin/restic" \
                  -o rclone.program='${sshAdminClient}/bin/clan-restic-ssh-admin' \
                  -o rclone.args="restic-push@$server" \
                  -r "rclone:$client" \
                  --no-cache \
                  --password-file="$repokey" \
                  "$@"
            '';

            servers = builtins.attrNames roles.server.machines;
            clients = builtins.attrNames roles.client.machines;
            repos = lib.cartesianProduct {
              server = servers;
              client = clients;
            };

            findConfig =
              { type, option }:
              { server, client }:
              if (settings."${option}"."${server}"."${client}" or null) != null then
                settings."${option}"."${server}"."${client}"
              else
                lib.lists.findSingle (x: x != null) null
                  (throw "There are multiple backup ${type} config matches for server: ${server} and client: ${client}")
                  [
                    settings."${option}"."*"."${client}" or null
                    settings."${option}"."${server}"."*" or null
                    settings."${option}"."*"."*" or null
                  ];

            configMatches =
              find:
              lib.filter (x: x.config != null) (
                builtins.map (repo: {
                  inherit (repo) server client;
                  config = find repo;
                }) repos
              );

            cleanupConfigMatches = configMatches (findConfig {
              type = "cleanup";
              option = "backupCleanupSchedule";
            });

            mkRetentionPolicyArgument =
              type: value:
              builtins.replaceStrings [ "last-within" ] [ "within" ] (
                if builtins.isInt value then
                  "--keep-${type} ${toString value}"
                else
                  "--keep-${type}-within ${value}"
              );

            cleanupRetentionPolicyArguments =
              { keep, ... }:
              builtins.map
                (type: if (keep."${type}" != null) then mkRetentionPolicyArgument type keep."${type}" else null)
                [
                  "last"
                  "hourly"
                  "daily"
                  "weekly"
                  "monthly"
                  "yearly"
                ];

            cleanupBehaviorArguments =
              { dryRun, prune, ... }:
              [
                (if dryRun then "--dry-run" else null)
                (if prune then "--prune" else null)
              ];

            cleanupArgumentsString =
              {
                server,
                client,
                config,
              }:
              let
                retention = cleanupRetentionPolicyArguments config;
                behavior = cleanupBehaviorArguments config;

              in
              if retention != [ ] then
                lib.concatMapStrings (s: s + " ") (lib.filter (x: x != null) (retention ++ behavior))
              else
                throw "No retention policy declared for server: ${server} and client: ${client}";

            cleanupServiceName = configMatch: with configMatch; "restic-cleanup-${server}-${client}";

            mkCleanupService =
              configMatch:
              (
                with configMatch;
                lib.nameValuePair (cleanupServiceName configMatch) {
                  description = "Clean up backup snapshots for ${client} on ${server}";
                  serviceConfig = {
                    Type = "oneshot";
                    ExecStart = ''
                      ${resticAdminClient}/bin/clan-restic-admin ${server} ${client} --no-cache forget ${cleanupArgumentsString configMatch}
                    '';
                    RemainAfterExit = false;
                    NoNewPrivileges = true;
                    PrivateTmp = true;
                    ProtectSystem = "strict";
                    ProtectHome = true;
                    User = "restic-admin";
                    Group = "restic";
                  };
                  wantedBy = [ ];
                }
              );

            mkCleanupTimer =
              configMatch:
              let
                coalesce = x: default: if x != null then x else default;
              in
              lib.nameValuePair "${cleanupServiceName configMatch}" {
                description = with configMatch; "Timer to clean up backup snapshots for ${client} on ${server}";
                wantedBy = [ "timers.target" ];
                timerConfig = (coalesce configMatch.config.timerConfig { }) // {
                  Unit = "${cleanupServiceName configMatch}.service";
                };
              };

            checkingConfigMatches = configMatches (findConfig {
              type = "checking";
              option = "backupCheckSchedule";
            });

            cleanupArguments =
              {
                config,
              }:
              if (config.readData == "all") then
                "--read-data"
              else if (config.readData != null) then
                "--read-data-subset=" + config.readData
              else
                null;

            checkingServiceName = configMatch: with configMatch; "restic-checking-${server}-${client}";

            mkCheckingService =
              configMatch:
              (
                with configMatch;
                lib.nameValuePair (cleanupServiceName configMatch) {
                  description = "Checking backup repo data for ${client} on ${server}";
                  serviceConfig = {
                    Type = "oneshot";
                    ExecStart = ''
                      ${resticAdminClient}/bin/clan-restic-admin ${server} ${client} check ${cleanupArguments configMatch}
                    '';
                    RemainAfterExit = false;
                    NoNewPrivileges = true;
                    PrivateTmp = true;
                    ProtectSystem = "strict";
                    ProtectHome = true;
                    User = "restic-admin";
                    Group = "restic";
                  };
                  wantedBy = [ ];
                }
              );

            mkCheckingTimer =
              configMatch:
              let
                coalesce = x: default: if x != null then x else default;
              in
              lib.nameValuePair "${checkingServiceName configMatch}" {
                description = with configMatch; "Timer to check backup repo data ${client} on ${server}";
                wantedBy = [ "timers.target" ];
                timerConfig = (coalesce configMatch.config.timerConfig { }) // {
                  Unit = "${checkingServiceName configMatch}.service";
                };
              };

          in
          {
            clan.core.vars.generators =
              lib.recursiveUpdate
                {
                  restic-ssh-admin = {
                    files."restic.ssh.pub".secret = false;
                    files."restic.ssh" = {
                      owner = "restic-admin";
                      group = "restic";
                      mode = "0400";
                    };
                    runtimeInputs = [ pkgs.openssh ];
                    script = ''ssh-keygen -t ed25519 -N "" -C "" -f "$out"/restic.ssh'';
                  };
                }
                (
                  lib.attrsets.mapAttrs' (
                    machine: _:
                    lib.nameValuePair "restic-repokey-${machine}" {
                      share = true;
                      files."restic.repokey" = { };
                      runtimeInputs = [ pkgs.xkcdpass ];
                      script = ''xkcdpass -n 4 -d - > "$out"/restic.repokey'';
                    }
                  ) roles.client.machines
                );

            users = {
              groups.restic = { };

              users.restic-admin = {
                isNormalUser = true;
                hashedPassword = null;
                group = "restic";
              };
            };

            systemd.services = lib.listToAttrs (
              (builtins.map mkCleanupService cleanupConfigMatches)
              ++ (builtins.map mkCheckingService checkingConfigMatches)
            );

            systemd.timers = lib.listToAttrs (
              (builtins.map mkCleanupTimer cleanupConfigMatches)
              ++ (builtins.map mkCheckingTimer checkingConfigMatches)
            );

            # Include commands in system packages so they can also be used from user shells
            # Expecially `resticAdminClient` is useful to manage the repos manually (pruning etc.)
            environment.systemPackages = [
              findRepoKey
              sshAdminClient
              resticAdminClient
            ];
          };
      };
  };
}
