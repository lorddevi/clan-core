{ ... }:
{
  _class = "clan.service";
  manifest.name = "clan-core/tor-ssh";
  manifest.description = "SSH access over Tor hidden service";
  manifest.categories = [ "Network" ];

  roles.default = {
    interface =
      { lib, ... }:
      {
        options.sshPort = lib.mkOption {
          type = lib.types.port;
          default = 22;
          description = "SSH port to expose through Tor";
        };
      };

    perInstance =
      { settings, ... }:
      {
        nixosModule =
          {
            config,
            lib,
            pkgs,
            ...
          }:
          {
            services.tor = {
              enable = true;
              relay.onionServices."ssh" = {
                version = 3;
                map = [
                  {
                    port = settings.sshPort;
                    target = {
                      addr = "127.0.0.1";
                      port = builtins.head (config.services.openssh.ports);
                    };
                  }
                ];
                secretKey = config.clan.core.vars.generators.tor-ssh.files.private.path;
              };
            };

            services.openssh.enable = lib.mkDefault true;

            clan.core.vars.generators.tor-ssh = {
              files.private = { };
              files.hostname.deploy = false;
              runtimeInputs = [ pkgs.tor ];
              script = ''
                temp=$(mktemp -d)
                cat > "$temp/torrc" <<EOF
                DataDirectory $temp
                HiddenServiceDir $temp/hs
                HiddenServicePort ${toString settings.sshPort}
                EOF
                timeout 5 tor -f "$temp/torrc" >/dev/null 2>&1 || true
                cp "$temp/hs/hs_ed25519_secret_key" "$out/private"
                cp "$temp/hs/hostname" "$out/hostname"
                rm -rf "$temp"
              '';
            };
          };
      };
  };
}
