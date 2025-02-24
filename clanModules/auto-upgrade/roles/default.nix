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
    system.autoUpgrade = {
      flake = "path:${repoDir}";
      enable = true;
      dates = "02:00";
      randomizedDelaySec = "45min";
    };

    services.gitDaemon = {

      exportAll = true;
      enable = true;
      basePath = repoDir;

      # TODO we might want to set this to a VPN address
      listenAddress = "0.0.0.0";
      port = 10101;

    };

    systemd.services.auto-upgrade-sync = {
      serviceConfig = {
        User = config.services.gitDaemon.user;
        Group = config.services.gitDaemon.group;
      };
      script = # sh
        ''
          # Ensure we have a repository
          mkdir -p ${repoDir}
          ${git} status || ${git} init .

          # Ensure remotes are set up correctly
          remotes=(${(builtins.concatStringsSep " " cfg.peers)})
          for remote in "''${remotes[@]}"; do
            if ${git} remote | grep -q "^''${remote}$"; then
              ${git} remote set-url "$remote" git://"$remote":${config.services.gitDaemon.port}
            else
              ${git} remote add "$remote" git://"$remote":${config.services.gitDaemon.port}
            fi
          done

          # Fetch all remotes
          ${git} fetch --all
        '';
    };
  };
}
