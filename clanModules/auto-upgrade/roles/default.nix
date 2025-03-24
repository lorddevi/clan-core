{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.clan.autoUpgrade;
  repoDir = "/var/lib/auto-upgrade";
  git = "${lib.getExe pkgs.git} -C ${repoDir}";
in
{
  options.clan.autoUpgrade = {

    refScript = lib.mkOption {
      type = lib.types.str;
      description = ''
        Script which returns a commit hash. If the hash is found in the
        repository after fetching all remotes, the system will be rebuild to this
        version.
      '';
    };

    peers = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      description = ''
        List of peers (hostnames) to try to fetch from.
        You should make sure these are reachable from the machine and can be
        resolved, e.g. by adding them to /etc/hosts
      '';
    };
  };

  config = {

    services.gitDaemon = {

      exportAll = true;
      enable = true;
      basePath = repoDir;

      # TODO we might want to set this to a VPN address
      listenAddress = "0.0.0.0";
      port = 10101;

    };

    systemd.services.git-daemon.serviceConfig.ExecStartPre = "-/usr/bin/mkdir ${repoDir}";
    systemd.services.git-daemon.serviceConfig.BindPaths = [ repoDir ];

    systemd.timers.auto-upgrade-sync.timerConfig = {
      randomizedDelaySec = "1min";
      Persistent = true;
    };

    systemd.services.auto-upgrade-sync = {

      restartIfChanged = false;
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];

      serviceConfig.BindPaths = [ repoDir ];

      serviceConfig.ExecStartPre = "-/usr/bin/mkdir ${repoDir}";

      script = # sh
        ''
          # Ensure we have a repository
          # mkdir -p ${repoDir}
          ${git} status || ${git} init .

          # Ensure remotes are set up correctly
          remotes=(${(toString cfg.peers)})
          for remote in "''${remotes[@]}"; do
            if ${git} remote | grep -q "^''${remote}$"; then
              ${git} remote set-url "$remote" git://"$remote":${toString config.services.gitDaemon.port}
            else
              ${git} remote add "$remote" git://"$remote":${toString config.services.gitDaemon.port}
            fi
          done

          # Fetch all remotes
          ${git} fetch --all

          # Rebuild specified commit
          ref=$(${cfg.refScript})
          ${git} checkout "$ref"
          nixos-rebuild switch --refresh --flake ${repoDir}
        '';
    };
  };
}
