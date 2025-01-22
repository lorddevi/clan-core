{
  config,
  lib,
  pkgs,
  ...
}:
{
  options = {

    clan.restic.directory = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/restic";
      description = ''
        The directory where the restic repositories are stored.
      '';
    };

    # clan.restic.listenPort = lib.mkOption {
    #   type = lib.types.int;
    #   example = 7000;
    #   default = 8123;
    #   description = "Port to listen on";
    # };
    #
    # clan.restic.listenAddr = lib.mkOption {
    #   type = lib.types.str;
    #   example = "0.0.0.0";
    #   default = "0.0.0.0";
    #   description = "Address to listen on";
    # };

  };

  config =
    let

      # machineDir = dir + "/machines/";
      machineName = config.clan.core.settings.machine.name;

      # Instances might be empty, if the module is not used via the inventory
      instances = config.clan.inventory.services.restic or { };

      # TODO maybe we should generalize this into a `getRoleMachines "client"`
      # utility function for the inventory
      client-hostnames = lib.foldlAttrs (
        acc: _instanceName: instanceConfig:
        acc
        ++ (
          if (builtins.elem machineName instanceConfig.roles.server.machines) then
            instanceConfig.roles.client.machines
          else
            [ ]
        )
      ) [ ] instances;

      mkGen = (import ../shared.nix { inherit pkgs; }).mkResticGenerator;
    in
    {

      clan.core.vars.generators =
        builtins.listToAttrs (
          map (machine: {
            name = "restic-${machine}";
            value = (mkGen machine);
          }) client-hostnames
        )

        // {

          restic-cert = rec {

            files."restic-key" = { };
            files."restic-cert".secret = false;

            share = true;

            runtimeInputs = [
              pkgs.coreutils
              pkgs.openssl
            ];

            validation.script = script;

            # Retic docs recommend:
            # openssl req -newkey rsa:2048 -nodes -x509 -keyout private_key
            # -out public_key -addext "subjectAltName =
            # IP:127.0.0.1,DNS:yourdomain.com"

            # TODO openssl will ask for Country,City,etc. Can we pass those as
            # prompts?

            # We use a wildcard cert for *.restic
            script = ''
              openssl req -newkey rsa:2048 -nodes -x509 \
              -keyout $out/restic-key \
              -out $out/restic-cert \
              -addext "subjectAltName = DNS:*.restic"
            '';

          };

          restic-server = {
            files."htpasswd" = { };

            runtimeInputs = [ pkgs.apacheHttpd ];

            # depend on all client's generators
            dependencies = lib.unique (map (machine: "restic-${machine}") client-hostnames);

            script = lib.concatMapStringsSep "\n" (machine: ''
              cat $in/restic-${machine}/restic-rest-pass | \
              htpasswd -B -i -n ${machine} >> $out/htpasswd
            '') client-hostnames;
          };

        };

      networking.firewall.allowedTCPPorts = [
        # config.clan.restic.listenPort
        8124
      ];

      systemd.paths.restic-htpasswd = {
        description = "Watch restic-rest .htpasswd for changes";
        pathConfig = {
          PathChanged = config.clan.core.vars.generators."restic-server".files."htpasswd".path;
          Unit = "restic-rest-server.service";
        };
      };

      systemd.services.restic-rest-server.serviceConfig = {

        # TODO not sure if this is the correct fix
        RestrictAddressFamilies = lib.mkForce "AF_INET AF_INET6";

        LoadCredential = [
          "restic-cert:${config.clan.core.vars.generators."restic-cert".files."restic-cert".path}"
          "restic-key:${config.clan.core.vars.generators."restic-cert".files."restic-key".path}"
          "htpasswd:${config.clan.core.vars.generators."restic-server".files."htpasswd".path}"
        ];
      };

      services.restic.server = rec {
        enable = true;
        # TODO: enable for metrics?
        # prometheus = true;
        privateRepos = true;
        # listenAddress = "${config.clan.restic.listenAddr}:${toString config.clan.restic.listenPort}";
        listenAddress = "0.0.0.0:8124";
        dataDir = config.clan.restic.directory;
        extraFlags = [
          "--htpasswd-file=%d/htpasswd"
          "--listen=${listenAddress}"
          "--tls"
          "--tls-cert=%d/restic-cert"
          "--tls-key=%d/restic-key"
        ];
      };
    };
}
