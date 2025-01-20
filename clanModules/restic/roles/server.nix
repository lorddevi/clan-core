{
  config,
  lib,
  self,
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

    clan.restic.listenPort = lib.mkOption {
      type = lib.types.int;
      example = 7000;
      default = 8111;
      description = "Port to listen on";
    };

    clan.restic.listenAddr = lib.mkOption {
      type = lib.types.str;
      example = "0.0.0.0";
      default = "0.0.0.0";
      description = "Address to listen on";
    };

  };

  config =
    let

      # dir = config.clan.core.settings.directory;
      # machineDir = dir + "/machines/";
      # machineName = config.clan.core.settings.machine.name;

      # Instances might be empty, if the module is not used via the inventory
      #
      # Type: { ${instanceName} :: { roles :: Roles } }
      #   Roles :: { ${role_name} :: { machines :: [string] } }
      # instances = config.clan.inventory.services.restic or { };

      # TODO maybe we should generalize this into a `getRoleMachines "client"`
      # utility function for the inventory

      # allClients = lib.foldlAttrs (
      #   acc: _instanceName: instanceConfig:
      #   acc
      #   ++ (
      #     if (builtins.elem machineName instanceConfig.roles.server.machines) then
      #       instanceConfig.roles.client.machines
      #     else
      #       [ ]
      #   )
      # ) [ ] instances;

      # Find all restic machines that have restic destinations defined
      restic-machines = lib.filterAttrs (
        _: machine-config: (builtins.hasAttr "restic" machine-config.config.clan)
      ) self.nixosConfigurations;

      restic-clients = lib.filterAttrs (
        _: machine-config: (builtins.hasAttr "destinations" machine-config.config.clan.restic)
      ) restic-machines;

      # hostDestinations looks like this:
      # [
      #   {
      #     exclude = [ ];
      #     host = "rest:https://host:8000";
      #     machineName = "ahorn";
      #     name = "local-nas";
      #     user = "local-nas";
      #   }
      #   {
      #     exclude = [ ];
      #     host = "rest:https://host:8000";
      #     machineName = "kfbox";
      #     name = "local-nas";
      #     user = "local-nas";
      #   }
      # ]

      hostDestinations = lib.flatten (
        lib.mapAttrsToList (
          # TODO can this be simplified ?
          # TODO filter out destinations from other servers (maybe?)
          n: v: (lib.mapAttrsToList (i: j: j) v.config.clan.restic.destinations)
        ) restic-clients
      );

    in
    {

      clan.core.vars.generators =
        builtins.listToAttrs (
          map (dest: {
            name = "restic-${dest.machineName}";
            value = rec {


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



            };
          }) hostDestinations
        )
        // {
          restic-server = rec {
            files."htpasswd" = { };

            runtimeInputs = [ pkgs.apacheHttpd ];

            # depend on all client's generators
            dependencies = lib.unique (map (dest: "restic-${dest.machineName}") hostDestinations);

            # TODO remove after debug
            validation.name = script;

            script =
              ''
                touch $out/htpasswd
              ''
              + lib.concatMapStringsSep "\n" (dest: ''
                echo "# ${dest.machineName}" >> $out/htpasswd
                cat $in/restic-${dest.machineName}/restic-rest-pass | \
                htpasswd -B -i -n ${dest.machineName} >> $out/htpasswd
              '') hostDestinations;
          };

        };

      networking.firewall.allowedTCPPorts = [
        config.clan.restic.listenPort
        8000
      ];

      systemd.services.restic-rest-server.serviceConfig = {

        # TODO not sure if this is the correct fix
        RestrictAddressFamilies = lib.mkForce "AF_INETAF_INET6";

        LoadCredential = [
          "htpasswd:${config.clan.core.vars.generators."restic-server".files."htpasswd".path}"
        ];
      };

      services.restic.server = {
        enable = true;
        # TODO: enable for metrics?
        # prometheus = true;
        privateRepos = true;
        # listenAddress = "${config.clan.restic.listenAddr}:${toString config.clan.restic.listenPort}";
        listenAddress = "0.0.0.0:8000";
        dataDir = config.clan.restic.directory;
        extraFlags = [
          "--htpasswd-file=%d/htpasswd"
          # "--listen=${toString config.clan.restic.listenPort}"
          # "--listen=[::]:8000"

          # TODO set up TLS
          # --tls                    turn on TLS support
          # --tls-cert string        TLS certificate path
          # --tls-key string         TLS key path
        ];
      };
    };
}
